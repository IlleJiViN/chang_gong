[CmdletBinding(PositionalBinding = $false)]
param(
    [Parameter(Position = 0)][ValidateRange(0,100)][int]$Duty,
    [Parameter(Position = 1)][ValidateRange(0.1,10)][double]$Seconds,
    [ValidateRange(50,40000)][int]$Hz,
    [string]$Port, [switch]$Stop, [switch]$Full, [switch]$Compare,
    [string]$Config = (Join-Path $PSScriptRoot 'motor_config.json'),
    [switch]$DryRun
)
$ErrorActionPreference = 'Stop'
if (($Stop -and ($Full -or $Compare)) -or ($Full -and $Compare)) {
    throw 'Use only one of -Stop, -Full, or -Compare.'
}
$manual = !($Stop -or $Full -or $Compare)
if (!$manual -and ($PSBoundParameters.ContainsKey('Duty') -or
                  $PSBoundParameters.ContainsKey('Seconds') -or $PSBoundParameters.ContainsKey('Hz'))) {
    throw 'Use direct settings or a test-mode switch, not both.'
}

# Read calibration on every invocation; changing it does not require reflashing.
$settings = Get-Content -LiteralPath $Config -Raw | ConvertFrom-Json
$ranges = @{
    minimumDutyPercent = @(1,100,$true)
    defaultSeconds = @(0.1,10,$false)
    defaultHz = @(50,40000,$true)
}
foreach ($name in $ranges.Keys) {
    $value = $settings.$name
    if ($value -isnot [ValueType] -or $value -is [bool]) { throw "Config '$name' must be a number." }
    try { $number = [double]$value } catch { throw "Config '$name' must be a number." }
    $range = $ranges[$name]
    if ([double]::IsNaN($number) -or [double]::IsInfinity($number) -or
        $number -lt $range[0] -or $number -gt $range[1] -or
        ($range[2] -and $number -ne [Math]::Floor($number))) {
        throw "Config '$name' is outside its valid range $($range[0])..$($range[1])."
    }
}
if ($settings.defaultPort -isnot [string] -or [string]::IsNullOrWhiteSpace($settings.defaultPort)) {
    throw "Config 'defaultPort' must be a nonempty string."
}
$minimumDuty = [int]$settings.minimumDutyPercent
if (!$PSBoundParameters.ContainsKey('Duty')) { $Duty = $minimumDuty }
if (!$PSBoundParameters.ContainsKey('Seconds')) { $Seconds = $settings.defaultSeconds }
if (!$PSBoundParameters.ContainsKey('Hz')) { $Hz = $settings.defaultHz }
if (!$PSBoundParameters.ContainsKey('Port')) { $Port = $settings.defaultPort }
if ([string]::IsNullOrWhiteSpace($Port)) { throw 'Port must not be empty.' }
if (($manual -and $Duty -gt 0 -and $Duty -lt $minimumDuty) -or ($Compare -and $minimumDuty -gt 30)) {
    throw "Output is below the configured minimum of $minimumDuty%. Use 0 to stop or request $minimumDuty..100%. No command sent."
}
$durationMs = [int][Math]::Round($Seconds * 1000, [MidpointRounding]::AwayFromZero)
$command = if ($manual) { "m $Duty $durationMs $Hz" } elseif ($Stop) { 's' } elseif ($Full) { 'f' } else { 'c' }
if ($DryRun) {
    [pscustomobject]@{
        Mode = $(if ($manual) { 'MANUAL' } elseif ($Stop) { 'STOP' } elseif ($Full) { 'FULL' } else { 'COMPARE' })
        Duty = $(if ($manual) { $Duty } elseif ($Stop) { 0 } elseif ($Full) { 100 } else { $null })
        Seconds = $(if ($manual) { $Seconds } elseif ($Full) { 1 } elseif ($Compare) { 3 } else { 0 })
        Hz = $(if ($manual) { $Hz } else { 20000 })
        Port = $Port
        MinimumDutyPercent = $minimumDuty
        Command = $command
    }
    return
}
$serial = [System.IO.Ports.SerialPort]::new($Port, 115200)
try {
    $serial.Open()
    # Some USB adapters reset the board on open. Wait without starting it.
    Start-Sleep -Seconds 2
    $startup = $serial.ReadExisting()
    if ($startup -match 'ERROR|assert failed') {
        [Console]::Write($startup)
        throw 'Firmware reported an error before the command; no run command sent.'
    }
    $serial.WriteLine($command)
    $log = ''
    $timer = [System.Diagnostics.Stopwatch]::StartNew()
    $captureMs = if ($manual) { $durationMs + 1500 } elseif ($Compare) { 4500 } else { 3500 }
    while ($timer.ElapsedMilliseconds -lt $captureMs) {
        $chunk = $serial.ReadExisting()
        if ($chunk) { [Console]::Write($chunk); $log += $chunk }
        Start-Sleep -Milliseconds 20
    }
    if ($log -match 'ERROR|assert failed|Rebooting|rst:0x') {
        throw 'Firmware error or unexpected reset.'
    }
    if ($manual) {
        $ack = "ACK MANUAL duty=$Duty ms=$durationMs hz=$Hz actual_hz="
        if ([regex]::Matches($log, [regex]::Escape($ack)).Count -ne 1) { throw 'Manual settings were not acknowledged.' }
        if ($Duty -eq 0) {
            if ($log -notmatch 'MOTOR STOP STBY=0' -or $log -match 'MOTOR START') { throw 'Expected a stop without starting.' }
        } else {
            $expectedDuty = [int][Math]::Floor((255 * $Duty + 50) / 100)
            foreach ($stage in @('MOTOR START mode=MANUAL', "MOTOR CUSTOM duty=$expectedDuty/255",
                                  'PINS STOP GPIO33=0 GPIO25=0 GPIO26=0', 'MOTOR DONE STBY=0')) {
                if ([regex]::Matches($log, [regex]::Escape($stage)).Count -ne 1) { throw "Missing or repeated manual stage: $stage" }
            }
            if ($log -notmatch '(?s)MOTOR START mode=MANUAL.*MOTOR CUSTOM.*MOTOR DONE STBY=0' -or
                $log -match 'MOTOR LOW|MOTOR HIGH|MOTOR PRIME|BUSY') { throw 'Unexpected manual command sequence.' }
            if ($Duty -eq 100 -and $log -notmatch 'PINS CUSTOM GPIO33=1 GPIO25=1 GPIO26=0') {
                throw 'Full-output pad levels did not match.'
            }
        }
    } elseif ($Stop) {
        if ($log -notmatch 'MOTOR STOP STBY=0') { throw 'No stop confirmation.' }
    } elseif ($Compare) {
        foreach ($stage in @('MOTOR START mode=COMPARE','MOTOR PRIME duty=255/255',
                              'PINS PRIME GPIO33=1 GPIO25=1 GPIO26=0',
                              'MOTOR LOW duty=77/255','MOTOR HIGH duty=153/255',
                              'PINS STOP GPIO33=0 GPIO25=0 GPIO26=0','MOTOR DONE STBY=0')) {
            if ([regex]::Matches($log, [regex]::Escape($stage)).Count -ne 1) {
                throw "Expected exactly one comparison stage: $stage"
            }
        }
        if ($log -notmatch '(?s)MOTOR PRIME.*MOTOR LOW.*MOTOR HIGH.*MOTOR DONE STBY=0') {
            throw 'Expected one completed 100% -> 30% -> 60% -> STOP sequence.'
        }
        foreach ($percent in @(30,60)) {
            $reading = [regex]::Matches($log, "PWM GPIO25 requested=$percent% sampled=(\d+)% samples=(\d+)")
            if ($reading.Count -ne 1 -or [int]$reading[0].Groups[2].Value -le 0 -or
                [Math]::Abs([int]$reading[0].Groups[1].Value - $percent) -gt 12) {
                throw "GPIO25 PWM readback did not match the $percent% request within sampling tolerance."
            }
        }
    } elseif ($Full) {
        if ([regex]::Matches($log, 'MOTOR START mode=FULL').Count -ne 1 -or
            [regex]::Matches($log, 'MOTOR FULL duty=255/255').Count -ne 1 -or
            [regex]::Matches($log, 'PINS FULL GPIO33=1 GPIO25=1 GPIO26=0').Count -ne 1 -or
            [regex]::Matches($log, 'PINS STOP GPIO33=0 GPIO25=0 GPIO26=0').Count -ne 1 -or
            [regex]::Matches($log, 'MOTOR DONE STBY=0').Count -ne 1 -or
            $log -match 'MOTOR LOW|MOTOR HIGH' -or
            $log -notmatch '(?s)MOTOR START mode=FULL.*MOTOR FULL duty=255/255.*MOTOR DONE STBY=0') {
            throw 'Expected one 100% -> STOP sequence with matching ESP32 pad levels.'
        }
    } elseif (
        [regex]::Matches($log, 'MOTOR START').Count -ne 1 -or
        [regex]::Matches($log, 'MOTOR LOW').Count -ne 1 -or
        [regex]::Matches($log, 'MOTOR HIGH').Count -ne 1 -or
        [regex]::Matches($log, 'MOTOR DONE STBY=0').Count -ne 1 -or
        $log -notmatch '(?s)MOTOR START.*MOTOR LOW.*MOTOR HIGH.*MOTOR DONE STBY=0') {
        throw 'Expected one completed LOW -> HIGH -> STOP sequence.'
    }
    Write-Host 'PASS: firmware command sequence confirmed; physical rotation must be checked visually.'
} finally {
    if ($serial.IsOpen) {
        # Also request stop if a timeout or error interrupted the check.
        try { $serial.Write("s`n") } finally { $serial.Close() }
    }
    $serial.Dispose()
}
