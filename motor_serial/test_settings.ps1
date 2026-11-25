$ErrorActionPreference = 'Stop'
$run = Join-Path $PSScriptRoot 'run.ps1'
$configPath = Join-Path $PSScriptRoot 'motor_config.json'
$temporaryConfig = [System.IO.Path]::GetTempFileName()
$checks = 0

function Assert([bool]$Condition, [string]$Message) {
    if (!$Condition) { throw $Message }
    $script:checks++
}

function Expect-Rejection([scriptblock]$Action, [string]$Pattern = '.') {
    $caught = $null
    try { & $Action | Out-Null } catch { $caught = $_.Exception.Message }
    Assert ($null -ne $caught -and $caught -match $Pattern) "Expected rejection matching '$Pattern'; got '$caught'."
}

try {
    # DryRun returns before SerialPort is constructed; these checks need no board.
    $config = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json
    $minimum = [int]$config.minimumDutyPercent
    $preview = & $run -DryRun
    Assert ($preview.Duty -eq $minimum -and $preview.MinimumDutyPercent -eq $minimum) 'Default command must use configured minimum.'
    Assert ($preview.Seconds -eq $config.defaultSeconds -and $preview.Hz -eq $config.defaultHz -and
            $preview.Port -eq $config.defaultPort) 'Config defaults were not applied.'
    $preview = & $run 0 -DryRun
    Assert ($preview.Duty -eq 0 -and $preview.Command -match '^m 0 ') 'Zero must remain stop.'
    $preview = & $run $minimum -DryRun
    Assert ($preview.Duty -eq $minimum) 'Minimum boundary must be accepted without alteration.'
    $preview = & $run 100 2 -Hz 1000 -Port COM9 -DryRun
    Assert ($preview.Command -eq 'm 100 2000 1000' -and $preview.Port -eq 'COM9') 'Explicit settings must override defaults.'
    if ($minimum -gt 1) {
        Expect-Rejection { & $run ($minimum - 1) -DryRun } 'configured minimum'
        Expect-Rejection { & $run ($minimum - 1) -Port INVALID_TEST_PORT } 'configured minimum'
    }
    Expect-Rejection { & $run -Duty 101 -DryRun }
    Expect-Rejection { & $run -Duty 100 -Seconds 11 -DryRun }
    Expect-Rejection { & $run -Duty 100 -Hz 49 -DryRun }
    Expect-Rejection { & $run -Duty 100 -Full -DryRun }
    Expect-Rejection { & $run -Full -Compare -DryRun }
    $preview = & $run -Full -DryRun
    Assert ($preview.Duty -eq 100 -and $preview.Command -eq 'f') 'Full test must remain available.'
    $preview = & $run -Stop -DryRun
    Assert ($preview.Command -eq 's') 'Explicit stop must remain available.'

    $alternative = [ordered]@{ minimumDutyPercent=85; defaultSeconds=0.2; defaultHz=1000; defaultPort='COM7' }
    $alternative | ConvertTo-Json | Set-Content -LiteralPath $temporaryConfig -Encoding utf8
    $preview = & $run -Config $temporaryConfig -DryRun
    Assert ($preview.Duty -eq 85 -and $preview.Command -eq 'm 85 200 1000' -and $preview.Port -eq 'COM7') 'Alternate config was not loaded.'
    Expect-Rejection { & $run 84 -Config $temporaryConfig -DryRun } 'configured minimum'
    Expect-Rejection { & $run -Compare -Config $temporaryConfig -DryRun } 'configured minimum'
    $alternative.minimumDutyPercent = 30
    $alternative | ConvertTo-Json | Set-Content -LiteralPath $temporaryConfig -Encoding utf8
    $preview = & $run -Compare -Config $temporaryConfig -DryRun
    Assert ($preview.Command -eq 'c') 'Comparison test should work when its 30% step meets the configured minimum.'

    foreach ($badValue in @('70',$true,0,101,70.5)) {
        $alternative.minimumDutyPercent = $badValue
        $alternative | ConvertTo-Json | Set-Content -LiteralPath $temporaryConfig -Encoding utf8
        Expect-Rejection { & $run -Config $temporaryConfig -DryRun } 'Config'
    }
    $alternative.minimumDutyPercent = 70
    $alternative.defaultSeconds = 0
    $alternative | ConvertTo-Json | Set-Content -LiteralPath $temporaryConfig -Encoding utf8
    Expect-Rejection { & $run -Config $temporaryConfig -DryRun } 'defaultSeconds'
    $alternative.defaultSeconds = 1
    $alternative.defaultHz = 40001
    $alternative | ConvertTo-Json | Set-Content -LiteralPath $temporaryConfig -Encoding utf8
    Expect-Rejection { & $run -Config $temporaryConfig -DryRun } 'defaultHz'
    $alternative.defaultHz = 20000
    $alternative.defaultPort = ' '
    $alternative | ConvertTo-Json | Set-Content -LiteralPath $temporaryConfig -Encoding utf8
    Expect-Rejection { & $run -Config $temporaryConfig -DryRun } 'defaultPort'
    '{}' | Set-Content -LiteralPath $temporaryConfig -Encoding utf8
    Expect-Rejection { & $run -Config $temporaryConfig -DryRun } 'Config'
    '{broken' | Set-Content -LiteralPath $temporaryConfig -Encoding utf8
    Expect-Rejection { & $run -Config $temporaryConfig -DryRun }
    Expect-Rejection { & $run -Config ($temporaryConfig + '.missing') -DryRun }
    Write-Output "PASS: $checks board-free settings checks; no serial port opened and no motor command sent."
} finally {
    Remove-Item -LiteralPath $temporaryConfig -ErrorAction SilentlyContinue
}
