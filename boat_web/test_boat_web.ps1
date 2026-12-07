param([string]$Address)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
$source = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'boat_web.ino') -Raw -Encoding UTF8
[xml]$drawing = Get-Content -LiteralPath (Join-Path $projectRoot '아틀란티스_보트_점퍼선배선도.svg') -Raw -Encoding UTF8
foreach ($mapping in @(@('AIN1',25,'W10','DRV.AIN1'), @('AIN2',26,'W11','DRV.AIN2'),
        @('STBY',33,'W12','DRV.STBY'), @('SERVO',27,'W13','SERVO.SIG'))) {
    $wire = $drawing.SelectSingleNode("//*[@id='$($mapping[2])']")
    if (!$wire -or $source -notmatch "constexpr uint8_t $($mapping[0])_PIN = $($mapping[1]);" -or
        $wire.GetAttribute('data-from') -ne "ESP.GPIO$($mapping[1])" -or
        $wire.GetAttribute('data-to') -ne $mapping[3]) {
        throw "Firmware/diagram mismatch: $($mapping[0])"
    }
}
Write-Output 'PASS: original ESP32, DRV8833 and MG996R control wiring matches the sketch.'

$build = Join-Path $projectRoot 'build/boat_web_tests'
New-Item -Path $build -ItemType Directory -Force | Out-Null
$testSource = Join-Path $PSScriptRoot 'tests/control_test.cpp'
$testExe = Join-Path $build 'control_test.exe'
if (!(Get-Command cl,clang++,g++ -ErrorAction SilentlyContinue | Select-Object -First 1)) {
    $vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio/Installer/vswhere.exe'
    if (Test-Path -LiteralPath $vswhere) {
        $vs = & $vswhere -latest -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
        if ($vs) {
            Import-Module (Join-Path $vs 'Common7/Tools/Microsoft.VisualStudio.DevShell.dll')
            Enter-VsDevShell -VsInstallPath $vs -SkipAutomaticLocation -DevCmdArguments '-arch=x64 -host_arch=x64' | Out-Null
        }
    }
}
if (Get-Command cl -ErrorAction SilentlyContinue) {
    & cl /nologo /std:c++17 /W4 /EHsc "/Fo$build/control_test.obj" "/Fe$testExe" $testSource
} elseif ($cpp = Get-Command clang++,g++ -ErrorAction SilentlyContinue | Select-Object -First 1) {
    & $cpp.Source -std=c++17 -Wall -Wextra $testSource -o $testExe
} else {
    throw 'A host C++ compiler (MSVC, Clang, or GCC) is required for the controller test.'
}
if ($LASTEXITCODE -ne 0) { throw 'Controller test compilation failed.' }
& $testExe
if ($LASTEXITCODE -ne 0) { throw 'Controller ramp, steering or timeout test failed.' }
Write-Output 'PASS: simultaneous controls, minimum/maximum drive, release, reversal pause, steering center and session timeout.'

if (Get-Command node -ErrorAction SilentlyContinue) {
    & node (Join-Path $PSScriptRoot 'tests/test_page.cjs')
    if ($LASTEXITCODE -ne 0) { throw 'Browser controls test failed.' }
} else { Write-Output 'SKIP: browser controls test requires Node.js.' }

if ($Address) {
    $status = Invoke-RestMethod -Uri "http://$Address/api/status" -TimeoutSec 4
    if ($status.firmware -ne 'boat_web' -or $status.fault -or $status.armed -or
        $status.drive.stby -or $status.drive.pwm -ne 0) {
        throw 'Expected boat_web firmware online with propulsion stopped and control disarmed.'
    }
    Write-Output "PASS: $($status.ip) returned its idle state over HTTP. No control commands sent."
}
