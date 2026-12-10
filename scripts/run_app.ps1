param(
    [switch]$CheckOnly
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $ProjectRoot ".runtime\Scripts\python.exe"
$Ready = Join-Path $ProjectRoot ".runtime\ready.txt"

if (-not (Test-Path -LiteralPath $Python -PathType Leaf) -or
    -not (Test-Path -LiteralPath $Ready -PathType Leaf)) {
    throw @"
AI Stroke runtime is not ready.
Create it with:
powershell -NoProfile -ExecutionPolicy Bypass -File .\installer\runtime.ps1 -RuntimeRoot "$ProjectRoot\.runtime"
"@
}

Set-Location $ProjectRoot

& $Python (Join-Path $PSScriptRoot "check_runtime.py")
if ($LASTEXITCODE -ne 0) { throw "AI Stroke runtime validation failed." }

if ($CheckOnly) { exit 0 }

& $Python -m launcher.desktop_launcher
exit $LASTEXITCODE
