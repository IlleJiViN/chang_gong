param([string]$Address, [switch]$AllowSixAxis, [switch]$AllowCompatibleModel)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
$source = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'imu_test.ino') -Raw -Encoding UTF8
[xml]$drawing = Get-Content -LiteralPath (Join-Path $projectRoot '아틀란티스_보트_점퍼선배선도.svg') -Raw -Encoding UTF8
foreach ($mapping in @(@('SDA',21), @('SCL',22), @('STBY',33), @('AIN1',25), @('AIN2',26), @('SERVO',27))) {
    if ($source -notmatch "constexpr uint8_t $($mapping[0])_PIN = $($mapping[1]);") {
        throw "Unexpected GPIO assignment: $($mapping[0])"
    }
}
$expectedWires = @{
    W06=@('ESP.GND','RAIL.GND.1'); W07=@('ESP.3V3','RAIL.3V3.0')
    W08=@('ESP.GPIO21','BB.a6'); W09=@('ESP.GPIO22','BB.a5')
    W18=@('RAIL.3V3.2','BB.a3'); W19=@('RAIL.GND.3','BB.a4')
    W20=@('RAIL.3V3.10','BB.a11'); W21=@('RAIL.GND.7','BB.a9')
    W22=@('RAIL.GND.11','BB.a12'); W23=@('BB.e3','BB.f3')
    W24=@('BB.e4','BB.f4'); W25=@('BB.e5','BB.f5'); W26=@('BB.e6','BB.f6')
    W27=@('BB.e9','BB.f9'); W28=@('BB.e11','BB.f11'); W29=@('BB.e12','BB.f12')
}
foreach ($entry in $expectedWires.GetEnumerator()) {
    $wire = $drawing.SelectSingleNode("//*[@id='$($entry.Key)']")
    if (!$wire -or $wire.GetAttribute('data-from') -ne $entry.Value[0] -or
        $wire.GetAttribute('data-to') -ne $entry.Value[1]) {
        throw "IMU diagram connection mismatch: $($entry.Key)"
    }
}
$compiler = Get-ChildItem -Path "$env:LOCALAPPDATA/Arduino15/packages/esp32/tools/esp-x32/*/bin/xtensa-esp32-elf-g++.exe" -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending | Select-Object -First 1 -ExpandProperty FullName
if (!$compiler) { throw 'Install the ESP32 Arduino core first; its C++ compiler is required for data checks.' }
& $compiler -std=gnu++17 -x c++ -fsyntax-only (Join-Path $PSScriptRoot 'tests/data_checks.cpp')
if ($LASTEXITCODE -ne 0) { throw 'Firmware data conversion/freshness assertions failed.' }
Write-Output 'PASS: original IMU wiring, GPIO assignments, signed decoding, unit conversion and freshness boundaries.'
$node = Get-Command node -ErrorAction SilentlyContinue
if ($node) {
    & $node.Source (Join-Path $PSScriptRoot 'tests/test_viewer.cjs')
    if ($LASTEXITCODE -ne 0) { throw '3D viewer checks failed.' }
} else { Write-Output 'SKIP: optional 3D viewer checks need Node.js.' }
if (!$Address) {
    Write-Output 'Offline checks only; no serial port opened, ping sent or HTTP request made.'
    return
}

$endpoint = [Uri]"http://$Address/api/imu"
$samplePeriod = [int][regex]::Match($source, 'SAMPLE_MS = ([0-9]+);').Groups[1].Value
$maxAge = [int][regex]::Match($source, 'MAX_AGE_MS = ([0-9]+);').Groups[1].Value
$previous = $null
foreach ($attempt in 1..3) {
    $data = Invoke-RestMethod -Uri $endpoint -TimeoutSec 5
    if ($data.firmware -ne 'imu_test' -or $data.sample_period_ms -ne $samplePeriod) {
        throw "Expected imu_test firmware with $samplePeriod ms sampling. Upload the matching sketch first."
    }
    $sensorNames = if ($AllowSixAxis) { @('imu') } else { @('imu','mag') }
    foreach ($name in $sensorNames) {
        $sensor = $data.$name
        $identities = if ($name -eq 'imu') {
            if ($AllowSixAxis -or $AllowCompatibleModel) { @(0x71,0x70,0x73) } else { @(0x71) }
        } else { @(0x48) }
        if (!$sensor -or $sensor.valid -ne $true -or $sensor.status -ne 'ok' -or
            $sensor.who_am_i -notin $identities) {
            throw "$name not healthy: status=$($sensor.status), identity=$($sensor.who_am_i), valid=$($sensor.valid)"
        }
        if ($null -eq $sensor.sample_ms -or $null -eq $sensor.age_ms -or
            $sensor.age_ms -lt 0 -or $sensor.age_ms -gt $maxAge -or $sensor.sample_count -lt 1) {
            throw "$name has missing or stale sample metadata."
        }
        $expectedAge = ([long]$data.uptime_ms - [long]$sensor.sample_ms + 4294967296) % 4294967296
        if ($sensor.age_ms -ne $expectedAge) { throw "$name has inconsistent sample timestamps." }
        if ($previous -and ($sensor.sample_count -le $previous.$name.sample_count -or
                $sensor.sample_ms -eq $previous.$name.sample_ms)) {
            throw "$name samples are not advancing."
        }
    }
    $vectors = @(@('imu','accel_raw'), @('imu','accel_g'), @('imu','gyro_raw'), @('imu','gyro_dps'))
    if (!$AllowSixAxis) { $vectors += @(@('mag','raw'), @('mag','ut')) }
    foreach ($pair in $vectors) {
        $values = $data.($pair[0]).($pair[1])
        if ($null -eq $values -or @($values).Count -ne 3) { throw "Missing 3-axis vector: $pair" }
        foreach ($value in $values) {
            if ($null -eq $value -or [double]::IsNaN([double]$value) -or [double]::IsInfinity([double]$value)) {
                throw "Invalid vector value: $pair"
            }
            if ($pair[1] -in @('accel_raw','gyro_raw','raw') -and
                ($value -lt -32768 -or $value -gt 32767 -or [math]::Truncate($value) -ne $value)) {
                throw "Raw vector must contain signed 16-bit integers: $pair"
            }
        }
    }
    Write-Output "SAMPLE $attempt MPU=$($data.imu.sample_count) AK8963=$($data.mag.sample_count) mag_status=$($data.mag.status)"
    $previous = $data
    if ($attempt -lt 3) { Start-Sleep -Milliseconds 500 }
}
if ($AllowSixAxis) {
    Write-Output 'PASS: compatible motion sensor and fresh 6-axis data. Magnetometer and MPU-9250 model match were NOT certified.'
} elseif ($AllowCompatibleModel) {
    Write-Output 'PASS: compatible motion sensor plus AK8963, finite 9-axis data and advancing fresh samples. Model differences remain reported.'
} else {
    Write-Output 'PASS: both sensor identities, finite 9-axis data and advancing fresh samples over HTTP.'
}
Write-Output 'Confirm stationary gravity and changes during tilt/rotation visually; this is not an accuracy calibration.'
if ($node -and !$AllowSixAxis) {
    $streamAddress = if ($previous.ip) { $previous.ip } else { $Address }
    & $node.Source (Join-Path $PSScriptRoot 'tests/test_stream.cjs') $streamAddress
    if ($LASTEXITCODE -ne 0) { throw 'Live stream/performance checks failed.' }
}
