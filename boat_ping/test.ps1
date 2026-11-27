param(
    [switch]$RunMotion,
    [string]$Address,
    [string]$Port = 'COM6'
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
$configText = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'config.h') -Raw -Encoding UTF8
$config = @{}
foreach ($name in @('MINIMUM_DUTY_PERCENT', 'MAXIMUM_DUTY_PERCENT', 'MOTOR_PWM_HZ',
        'RAMP_UP_MS', 'RAMP_DOWN_MS', 'DIRECTION_PAUSE_MS',
        'SERVO_CENTER_US', 'SERVO_FORWARD_US', 'SERVO_REVERSE_US')) {
    $match = [regex]::Match($configText, "constexpr uint32_t $name = ([0-9]+);")
    if (!$match.Success) { throw "Missing integer setting: $name" }
    $config[$name] = [long]$match.Groups[1].Value
}
if ($config.MINIMUM_DUTY_PERCENT -lt 1 -or
    $config.MAXIMUM_DUTY_PERCENT -lt $config.MINIMUM_DUTY_PERCENT -or
    $config.MAXIMUM_DUTY_PERCENT -gt 100 -or
    $config.MOTOR_PWM_HZ -lt 50 -or $config.MOTOR_PWM_HZ -gt 40000) {
    throw 'Invalid duty or PWM frequency configuration.'
}
foreach ($name in @('RAMP_UP_MS', 'RAMP_DOWN_MS', 'DIRECTION_PAUSE_MS')) {
    if ($config[$name] -lt 1 -or $config[$name] -gt 10000) { throw "Invalid duration: $name" }
}
foreach ($name in @('SERVO_CENTER_US', 'SERVO_FORWARD_US', 'SERVO_REVERSE_US')) {
    if ($config[$name] -lt 1000 -or $config[$name] -gt 2000) { throw "Invalid pulse width: $name" }
}

[xml]$drawing = Get-Content -LiteralPath (Join-Path $projectRoot '아틀란티스_보트_점퍼선배선도.svg') -Raw -Encoding UTF8
$source = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'boat_ping.ino') -Raw -Encoding UTF8
foreach ($mapping in @(@('AIN1', 25, 'W10', 'DRV.AIN1'), @('AIN2', 26, 'W11', 'DRV.AIN2'),
        @('STBY', 33, 'W12', 'DRV.STBY'), @('SERVO', 27, 'W13', 'SERVO.SIG'))) {
    $wire = $drawing.SelectSingleNode("//*[@id='$($mapping[2])']")
    if ($source -notmatch "constexpr uint8_t $($mapping[0])_PIN = $($mapping[1]);" -or
        !$wire -or $wire.GetAttribute('data-from') -ne "ESP.GPIO$($mapping[1])" -or
        $wire.GetAttribute('data-to') -ne $mapping[3]) {
        throw "Firmware/diagram mismatch: $($mapping[0])"
    }
}
Write-Output 'PASS: firmware configuration and four control wires match the original SVG.'
if (!$RunMotion) {
    Write-Output 'No serial port opened or ping sent. Use -RunMotion for the physical sequence check.'
    return
}

if ($Address) {
    $parsed = [System.Net.IPAddress]::Parse($Address)
    if ($parsed.AddressFamily -ne [System.Net.Sockets.AddressFamily]::InterNetwork) {
        throw 'Use the numeric IPv4 address printed by the ESP32.'
    }
}
$serial = [System.IO.Ports.SerialPort]::new($Port, 115200)
$serial.DtrEnable = $false
$serial.RtsEnable = $false
$serial.WriteTimeout = 1000
$pingClient = [System.Net.NetworkInformation.Ping]::new()
$needsStop = $false
$sequenceMs = 2 * (2 + $config.RAMP_UP_MS + $config.RAMP_DOWN_MS) + $config.DIRECTION_PAUSE_MS

function Read-For([int]$Milliseconds) {
    $timer = [System.Diagnostics.Stopwatch]::StartNew()
    $log = [System.Text.StringBuilder]::new()
    while ($timer.ElapsedMilliseconds -lt $Milliseconds) {
        [void]$log.Append($serial.ReadExisting())
        Start-Sleep -Milliseconds 10
    }
    $log.ToString()
}

function Send-Ping {
    $reply = $pingClient.Send($Address, 1000)
    if ($reply.Status -ne [System.Net.NetworkInformation.IPStatus]::Success) {
        throw "Ping failed: $($reply.Status)"
    }
}

function Assert-One-Run([string]$Log) {
    Write-Host $Log
    if ($Log -match 'ERROR|ABORT|HALTED|REJECT|assert failed|Rebooting|rst:0x') {
        throw 'Firmware reported an error, abort or reboot.'
    }
    $low = $config.MINIMUM_DUTY_PERCENT
    $high = $config.MAXIMUM_DUTY_PERCENT
    $center = $config.SERVO_CENTER_US
    $steps = @(
        'BOAT START #\d+',
        'BOAT FORWARD WAKE',
        "BOAT FORWARD UP duty=$low servo_us=$center",
        "BOAT FORWARD PEAK duty=$high servo_us=$($config.SERVO_FORWARD_US)",
        "BOAT FORWARD LOW duty=$low servo_us=$center",
        "BOAT PAUSE ms=$($config.DIRECTION_PAUSE_MS) STBY=0",
        'BOAT REVERSE WAKE',
        "BOAT REVERSE UP duty=$low servo_us=$center",
        "BOAT REVERSE PEAK duty=$high servo_us=$($config.SERVO_REVERSE_US)",
        "BOAT REVERSE LOW duty=$low servo_us=$center",
        "BOAT DONE #\d+ STBY=0 servo_us=$center"
    )
    $previousIndex = -1
    foreach ($step in $steps) {
        $matchesForStep = [regex]::Matches($Log, "(?m)^$step\r?$")
        if ($matchesForStep.Count -ne 1 -or $matchesForStep[0].Index -le $previousIndex) {
            throw "Expected exactly one ordered step: $step"
        }
        $previousIndex = $matchesForStep[0].Index
    }
    if ([regex]::Match($Log, 'BOAT START #(\d+)').Groups[1].Value -ne
        [regex]::Match($Log, 'BOAT DONE #(\d+)').Groups[1].Value) {
        throw 'START/DONE run IDs differ.'
    }
    $serial.Write('?')
    $status = Read-For 300
    if ($status -notmatch 'BOAT STATUS IDLE phase=0 wifi=UP STBY=0') {
        throw "Expected final idle/disabled status: $status"
    }
}

try {
    $serial.Open()
    $ready = ''
    for ($attempt = 0; $attempt -lt 30; ++$attempt) {
        $serial.Write('?')
        $ready = Read-For 500
        if ($ready -match 'BOAT STATUS HALTED|ERROR|BOAT STATUS BUSY') {
            throw "Firmware is not ready: $ready"
        }
        if ($ready -match 'BOAT STATUS IDLE phase=0 wifi=UP STBY=0' -and
            $ready -match 'READY IP=([0-9.]+);') { break }
    }
    $ipMatch = [regex]::Match($ready, 'READY IP=([0-9.]+);')
    if (!$ipMatch.Success -or $ready -notmatch 'BOAT CONFIG ') {
        throw 'No ready boat_ping firmware found. Upload it, check Wi-Fi, and close other serial monitors.'
    }
    $expectedConfig = "min=$($config.MINIMUM_DUTY_PERCENT) max=$($config.MAXIMUM_DUTY_PERCENT) " +
        "motor_hz=$($config.MOTOR_PWM_HZ) " +
        "up_ms=$($config.RAMP_UP_MS) down_ms=$($config.RAMP_DOWN_MS) pause_ms=$($config.DIRECTION_PAUSE_MS) " +
        "center_us=$($config.SERVO_CENTER_US) forward_us=$($config.SERVO_FORWARD_US) " +
        "reverse_us=$($config.SERVO_REVERSE_US) total_ms=$sequenceMs"
    if (!$ready.Contains("BOAT CONFIG $expectedConfig")) {
        throw 'Uploaded configuration differs from config.h. Recompile and upload first.'
    }
    $reportedAddress = $ipMatch.Groups[1].Value
    if ($Address -and $Address -ne $reportedAddress) { throw "ESP32 reports $reportedAddress, not $Address." }
    $Address = $reportedAddress

    Write-Host "Checking one ping at $Address (this moves BOTH motors)..."
    $needsStop = $true
    Send-Ping
    Assert-One-Run (Read-For ($sequenceMs + 1200))
    $needsStop = $false

    if ($config.RAMP_UP_MS -ge 1000) {
        Write-Host 'Checking duplicate pings during the same sequence...'
        $needsStop = $true
        $timer = [System.Diagnostics.Stopwatch]::StartNew()
        Send-Ping
        $log = Read-For 80
        for ($i = 0; $i -lt 3; ++$i) {
            Send-Ping
            $log += Read-For 30
        }
        if ($timer.ElapsedMilliseconds -gt 800) {
            throw 'Ping burst exceeded 800 ms; duplicate check is inconclusive on this network.'
        }
        Assert-One-Run ($log + (Read-For ($sequenceMs + 1200)))
        $needsStop = $false
    } else {
        Write-Host 'SKIP duplicate burst: configure at least 1000 ms ramp-up for this timing check.'
    }

    Write-Host 'Checking a fresh ping after completion...'
    $needsStop = $true
    Send-Ping
    Assert-One-Run (Read-For ($sequenceMs + 1200))
    $needsStop = $false
    Write-Output 'PASS: ping replies, phase order, endpoints and final stop logs. Confirm actual motion visually.'
} finally {
    if ($serial.IsOpen) {
        if ($needsStop) {
            try {
                $serial.Write('s')
                Write-Host (Read-For 300)
            } catch { Write-Warning 'Could not send the serial stop; switch off external motor power.' }
        }
        $serial.Close()
    }
    $serial.Dispose()
    $pingClient.Dispose()
}
