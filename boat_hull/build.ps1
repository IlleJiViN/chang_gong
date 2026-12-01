param(
    [string]$Slicer,
    [double]$TubeOD = 6,
    [double]$ShaftOD = 3,
    [double]$SealOD = 8,
    [double]$SealWidth = 3
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$out = Join-Path $repo 'build/atlantis'
$envDir = Join-Path $repo 'build/boat-cad-env'
$python = Join-Path $envDir 'Scripts/python.exe'
if (-not $Slicer) {
    $found = Get-Command 'prusa-slicer-console.exe' -ErrorAction SilentlyContinue
    $Slicer = if ($found) { $found.Source } else {
        Join-Path $repo 'build/boat-tools/PrusaSlicer-2.9.7/prusa-slicer-console.exe'
    }
}
$Slicer = (Resolve-Path -LiteralPath $Slicer).Path
if (-not (Test-Path -LiteralPath $python)) {
    uv venv --python 3.12 $envDir
    if ($LASTEXITCODE) { throw 'Could not create CAD environment.' }
}
uv pip install --python $python -r (Join-Path $PSScriptRoot 'requirements.txt')
if ($LASTEXITCODE) { throw 'Could not install CAD dependencies.' }
$env:PYTHONUTF8 = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
& $python (Join-Path $PSScriptRoot 'boat.py') --tube-od $TubeOD --shaft-od $ShaftOD --seal-od $SealOD --seal-width $SealWidth
if ($LASTEXITCODE) { throw 'CAD export or clearance check failed.' }
& $python (Join-Path $PSScriptRoot 'slice_check.py') $Slicer
if ($LASTEXITCODE) { throw 'Slicer or toolpath check failed.' }
& $python (Join-Path $PSScriptRoot 'report.py')
if ($LASTEXITCODE) { throw 'Workbook or diagram export failed.' }
Copy-Item -LiteralPath (Join-Path $PSScriptRoot '조립안내.md') -Destination $out -Force
Copy-Item -LiteralPath (Join-Path $repo '아틀란티스_보트_점퍼선배선도.svg') -Destination $out -Force
# Retire generated linkage and foam templates from earlier versions of this kit.
foreach ($old in 'STL/lid.stl','STL/tiller.stl','STL/rudder.stl','STL/rudder_bracket.stl','폼_재단도_1대1.pdf') {
    $obsolete = Join-Path $out $old
    if (Test-Path -LiteralPath $obsolete) { Remove-Item -LiteralPath $obsolete }
}
$src = New-Item -ItemType Directory -Force (Join-Path $out 'boat_hull')
foreach ($name in 'boat.py','drawings.py','report.py','slice_check.py','build.ps1','requirements.txt','cubicon-estimate.ini','README.md','조립안내.md') {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot $name) -Destination $src.FullName -Force
}
$zip = Join-Path $repo 'build/Atlantis-print-kit.zip'
Compress-Archive -Path (Join-Path $out '*') -DestinationPath $zip -Force
Write-Output $zip
