param(
    [switch]$InstallVSCodeExtensions
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$PythonCommand = $null
$PythonArgs = @()
$Candidates = @(
    @{ Command = "py"; Args = @("-3.11") },
    @{ Command = "python"; Args = @() },
    @{ Command = "python3"; Args = @() }
)

foreach ($Candidate in $Candidates) {
    if (-not (Get-Command $Candidate.Command -ErrorAction SilentlyContinue)) { continue }
    try {
        $VersionOK = & $Candidate.Command @($Candidate.Args) -c `
            "import sys; print(sys.version_info >= (3, 10) and sys.version_info < (3, 13))" 2>$null
        if (($LASTEXITCODE -eq 0) -and ($VersionOK -eq "True")) {
            $PythonCommand = $Candidate.Command
            $PythonArgs = $Candidate.Args
            break
        }
    } catch {
        continue
    }
}

if (-not $PythonCommand) {
    throw @"
Khong tim thay Python 3.10-3.12 (khuyen nghi 3.11 x64).
Cai dat bang lenh sau, mo lai PowerShell, roi chay lai setup:
winget install --id Python.Python.3.11 -e
Neu winget khong dung duoc: https://www.python.org/downloads/release/python-3119/
"@
}

if (-not (Test-Path -LiteralPath ".venv\Scripts\python.exe")) {
    & $PythonCommand @PythonArgs -m venv .venv
}

$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
& $Python -m pip install --upgrade pip setuptools wheel
& $Python -m pip install -e ".[dev]"
& $Python -m pip check

if ($InstallVSCodeExtensions) {
    if (-not (Get-Command code -ErrorAction SilentlyContinue)) {
        throw "Khong tim thay lenh 'code'. Bat 'Shell Command: Install code command in PATH' trong VS Code."
    }

    $Extensions = @(
        "ms-python.python",
        "ms-python.vscode-pylance",
        "charliermarsh.ruff",
        "ms-python.debugpy",
        "tamasfe.even-better-toml",
        "redhat.vscode-yaml",
        "ms-vscode.powershell"
    )
    foreach ($Extension in $Extensions) {
        & code --install-extension $Extension
    }
}

Write-Host "Setup hoan tat. Chay: .\.venv\Scripts\Activate.ps1"
Write-Host "Test: python -m pytest"
Write-Host "App: python -m launcher.desktop_launcher"
