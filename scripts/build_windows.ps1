[CmdletBinding()]
param(
    [string]$InnoCompiler
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot

if ($env:OS -ne "Windows_NT") {
    throw "Build the desktop installer on Windows x64."
}

Push-Location $ProjectRoot
try {
    $Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
        $Python = (Get-Command python.exe -ErrorAction Stop).Source
    }
    & $Python -c "import sys, struct; sys.exit(not (sys.version_info[:2] in {(3, 10), (3, 11), (3, 12)} and struct.calcsize('P') == 8))"
    if ($LASTEXITCODE -ne 0) { throw "Use Python 3.10-3.12 x64." }
    & $Python -c "import PyInstaller, pytest"
    if ($LASTEXITCODE -ne 0) { throw 'Install build dependencies with python -m pip install -e ".[dev]".' }

    if ($InnoCompiler) {
        $InnoCompiler = (Get-Command $InnoCompiler -ErrorAction Stop).Source
    }
    else {
        $InnoCompiler = (Get-Command ISCC.exe -ErrorAction SilentlyContinue).Source
        if (-not $InnoCompiler) {
            $InnoCompiler = @(
                (Join-Path $ProjectRoot "build\tools\Inno Setup 6\ISCC.exe"),
                (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),
                (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe")
            ) | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
        }
    }
    if (-not $InnoCompiler) { throw "Install Inno Setup 6 or pass -InnoCompiler with the path to ISCC.exe." }

    & $Python scripts\verify_model.py
    if ($LASTEXITCODE -ne 0) { throw "Model checkpoint verification failed." }
    & $Python -m pytest
    if ($LASTEXITCODE -ne 0) { throw "Tests failed." }
    & $Python -m PyInstaller --noconfirm --clean AI_Stroke.spec
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }
    & $InnoCompiler installer\AI_Stroke.iss
    if ($LASTEXITCODE -ne 0) { throw "Installer compilation failed." }

    Get-ChildItem -LiteralPath (Join-Path $ProjectRoot "dist\installer") -Filter "AI_Stroke_Setup_*.exe" |
        Select-Object FullName, Length
}
finally {
    Pop-Location
}
