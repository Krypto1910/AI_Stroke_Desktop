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
    & $Python -c "import pytest"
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
    $Icon = Join-Path $ProjectRoot "assets\AI_Stroke_Sagittal.ico"
    if (-not (Test-Path -LiteralPath $Icon -PathType Leaf)) { throw "The AI Stroke application icon is missing." }
    $Csc = Join-Path $env:WINDIR "Microsoft.NET\Framework64\v4.0.30319\csc.exe"
    if (-not (Test-Path -LiteralPath $Csc -PathType Leaf)) { throw "The Windows .NET Framework C# compiler is missing." }

    $Stage = Join-Path $ProjectRoot ("build\online-" + [guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Path $Stage -Force | Out-Null
    foreach ($Folder in @("app", "core", "inference", "postprocessing", "preprocessing",
        "visualization", "export", "launcher", "config", ".streamlit")) {
        Get-ChildItem -LiteralPath (Join-Path $ProjectRoot $Folder) -Recurse -File -Force |
            Where-Object { $_.Extension -in @(".py", ".js", ".txt", ".yaml", ".json", ".toml") -and $_.Name -ne "secrets.toml" } |
            ForEach-Object {
                $Relative = $_.FullName.Substring($ProjectRoot.Length + 1)
                $Target = Join-Path $Stage $Relative
                New-Item -ItemType Directory -Path (Split-Path -Parent $Target) -Force | Out-Null
                Copy-Item -LiteralPath $_.FullName -Destination $Target
            }
    }
    New-Item -ItemType Directory -Path (Join-Path $Stage "models"), (Join-Path $Stage "assets"),
        (Join-Path $Stage "installer") -Force | Out-Null
    $Manifest = Get-Content -LiteralPath "config\model_manifest.json" -Raw | ConvertFrom-Json
    foreach ($Model in $Manifest.models.PSObject.Properties.Value) {
        Copy-Item -LiteralPath (Join-Path "models" $Model.checkpoint) -Destination (Join-Path $Stage "models")
    }
    Copy-Item -LiteralPath $Icon -Destination (Join-Path $Stage "assets")
    $RuntimeFiles = @("installer\runtime.ps1", "installer\requirements-windows.txt")
    Copy-Item -LiteralPath $RuntimeFiles -Destination (Join-Path $Stage "installer")
    $RuntimeKey = & $Python -c "from hashlib import sha256; from pathlib import Path; print(sha256(b''.join(Path(p).read_bytes() for p in ('installer/runtime.ps1', 'installer/requirements-windows.txt'))).hexdigest()[:16])"
    if ($LASTEXITCODE -ne 0) { throw "Could not calculate the runtime identifier." }
    Set-Content -LiteralPath (Join-Path $Stage "installer\runtime-key.txt") -Value $RuntimeKey -Encoding ASCII
    & $Csc /nologo /target:winexe /platform:x64 /optimize+ "/win32icon:$Icon" "/out:$Stage\AI_Stroke.exe" installer\Launcher.cs
    if ($LASTEXITCODE -ne 0) { throw "The AI Stroke launcher failed to compile." }
    Write-Host "Installer input: $Stage"
    & $InnoCompiler /Qp "/DStageDir=$Stage" installer\AI_Stroke.iss
    if ($LASTEXITCODE -ne 0) { throw "Installer compilation failed." }

    Get-ChildItem -LiteralPath (Join-Path $ProjectRoot "dist\installer") -Filter "AI_Stroke_Setup_*_Online.exe" |
        Select-Object FullName, Length
}
finally {
    Pop-Location
}
