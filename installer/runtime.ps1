param([Parameter(Mandatory = $true)][string]$RuntimeRoot)

$ErrorActionPreference = "Stop"
$DataRoot = Join-Path $env:LOCALAPPDATA "AI_Stroke"
$LogRoot = Join-Path $DataRoot "logs"
$PrivatePython = Join-Path $DataRoot "Python312"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

function Install-SignedPackage($Url, $Publisher, [string[]]$Arguments, [int[]]$SuccessCodes = @(0)) {
    $Download = Join-Path ([IO.Path]::GetTempPath()) ("AIStroke-" + [guid]::NewGuid() + ".exe")
    try {
        Invoke-WebRequest -Uri $Url -UseBasicParsing -OutFile $Download
        $Signature = Get-AuthenticodeSignature -LiteralPath $Download
        if ($Signature.Status -ne "Valid" -or $Signature.SignerCertificate.Subject -notmatch $Publisher) {
            throw "The installer signature could not be verified for $Url."
        }
        $Process = Start-Process -FilePath $Download -ArgumentList $Arguments -Wait -PassThru -WindowStyle Hidden
        if ($Process.ExitCode -notin $SuccessCodes) {
            throw "The installer from $Url exited with code $($Process.ExitCode)."
        }
    }
    finally {
        if (Test-Path -LiteralPath $Download) { Remove-Item -LiteralPath $Download -Force }
    }
}

function Find-Python {
    $Candidates = @((Join-Path $PrivatePython "python.exe"))
    foreach ($Hive in @("HKCU:", "HKLM:")) {
        foreach ($Version in @("3.12", "3.11")) {
            $Registration = Get-ItemProperty "$Hive\Software\Python\PythonCore\$Version\InstallPath" -ErrorAction SilentlyContinue
            if ($Registration.ExecutablePath) { $Candidates += $Registration.ExecutablePath }
        }
    }
    $Command = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($Command -and $Command.Source -notlike "*\WindowsApps\*") { $Candidates += $Command.Source }
    foreach ($Candidate in $Candidates) {
        if (Test-Path -LiteralPath $Candidate -PathType Leaf) {
            & $Candidate -c "import sys, struct, venv; sys.exit(not (sys.version_info[:2] in {(3, 11), (3, 12)} and struct.calcsize('P') == 8))"
            if ($LASTEXITCODE -eq 0) { return $Candidate }
        }
    }
}

function Test-WebView2 {
    $Client = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    foreach ($Path in @(
        "HKLM:\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\$Client",
        "HKCU:\SOFTWARE\Microsoft\EdgeUpdate\Clients\$Client"
    )) {
        $Version = (Get-ItemProperty -LiteralPath $Path -Name pv -ErrorAction SilentlyContinue).pv
        if ($Version -and $Version -ne "0.0.0.0") { return $true }
    }
    return $false
}

function Get-TorchFlavor {
    $Smi = Get-Command nvidia-smi.exe -ErrorAction SilentlyContinue
    if ($Smi) {
        $Gpus = @(& $Smi.Source --query-gpu=driver_version,compute_cap --format=csv,noheader)
        $Gpu = $Gpus | Select-Object -First 1
        if ($LASTEXITCODE -eq 0 -and $Gpu -match '^\s*(\d+\.\d+)\s*,\s*(\d+\.\d+)\s*$') {
            $Driver = [version]$Matches[1]
            $Capability = [version]$Matches[2]
            if ($Driver -ge [version]"580.88" -and $Capability -ge [version]"7.5") { return "cu130" }
            if ($Driver -ge [version]"560.76" -and $Capability -ge [version]"6.0") { return "cu126" }
        }
    }
    return "cpu"
}

function Install-Torch($Flavor) {
    $Torch = Get-Content -LiteralPath (Join-Path $PSScriptRoot "requirements-windows.txt") |
        Where-Object { $_ -like "torch==*" } | Select-Object -First 1
    $IsTorchWheel = $false
    & $VenvPython -m pip --isolated install --progress-bar raw --no-cache-dir --disable-pip-version-check --index-url "https://download.pytorch.org/whl/$Flavor" "$Torch+$Flavor" | ForEach-Object {
        if ($_ -match '^\s*Downloading\s') {
            $IsTorchWheel = $_ -match 'torch-[^\s]+\.whl\s+\('
        }
        if ($_ -match '^Progress (\d+) of (\d+)') {
            if ($IsTorchWheel -and [long]$Matches[2] -gt 0) {
                $Completed = [Math]::Min(1.0, [double]$Matches[1] / [double]$Matches[2])
                Write-Output "SETUP_PROGRESS: $([int](10 + $Completed * 43))"
            }
        } else {
            Write-Output $_
        }
        if ($_ -match '^Installing collected packages:') {
            Write-Output "SETUP: Installing PyTorch ($Flavor)..."
            Write-Output 'SETUP_PROGRESS: 55'
        }
    }
    if ($LASTEXITCODE -ne 0) { throw "Could not install PyTorch ($Flavor)." }
}

New-Item -ItemType Directory -Path $LogRoot, $RuntimeRoot -Force | Out-Null
$Log = Join-Path $LogRoot "setup.log"
Start-Transcript -LiteralPath $Log -Force | Out-Null
try {
    Write-Output "SETUP: Checking Python and Microsoft runtimes..."
    Write-Output 'SETUP_PROGRESS: 1'
    $VcRuntime = Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64" -ErrorAction SilentlyContinue
    if ($VcRuntime.Installed -ne 1 -or -not (Test-Path "$env:WINDIR\System32\vcruntime140_1.dll")) {
        Install-SignedPackage "https://aka.ms/vc14/vc_redist.x64.exe" "Microsoft Corporation" @("/install", "/quiet", "/norestart") @(0, 1638)
    }
    if (-not (Test-WebView2)) {
        Install-SignedPackage "https://go.microsoft.com/fwlink/p/?LinkId=2124703" "Microsoft Corporation" @("/silent", "/install")
        if (-not (Test-WebView2)) { throw "Microsoft Edge WebView2 Runtime was not detected after installation." }
    }
    $Python = Find-Python
    if (-not $Python) {
        Write-Output "SETUP: Installing Python 3.12 (64-bit)..."
        $Options = @("/quiet", "InstallAllUsers=0", "PrependPath=0", "Include_launcher=0",
            "Include_test=0", "Include_doc=0", "Include_tcltk=0", "Shortcuts=0", ('TargetDir="{0}"' -f $PrivatePython))
        Install-SignedPackage "https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe" "Python Software Foundation" $Options
        $Python = Find-Python
        if (-not $Python) { throw "Python installation did not produce a usable 64-bit Python 3.12 executable." }
    }

    $VenvPython = Join-Path $RuntimeRoot "Scripts\python.exe"
    Write-Output 'SETUP_PROGRESS: 5'
    & $Python -m venv $RuntimeRoot
    if ($LASTEXITCODE -ne 0) { throw "Could not create the AI Stroke virtual environment." }
    & $VenvPython -m pip --isolated install --no-cache-dir --disable-pip-version-check --index-url https://pypi.org/simple 'pip==26.3'
    if ($LASTEXITCODE -ne 0) { throw "Could not install the package installer." }
    $Flavor = Get-TorchFlavor
    Write-Output "SETUP: Downloading PyTorch ($Flavor)..."
    Write-Output 'SETUP_PROGRESS: 10'
    Install-Torch $Flavor
    if ($Flavor -ne "cpu") {
        & $VenvPython -c "import torch; print(torch.cuda.get_device_name()); print(torch.zeros(1, device='cuda').item())"
        if ($LASTEXITCODE -ne 0) {
            Write-Output "SETUP: CUDA initialization failed. Installing the CPU runtime..."
            & $VenvPython -m pip --isolated uninstall -y torch
            if ($LASTEXITCODE -ne 0) { throw "Could not remove the incompatible CUDA build." }
            $Flavor = "cpu"
            Install-Torch $Flavor
        }
    }

    Write-Output "SETUP: Installing application dependencies..."
    Write-Output 'SETUP_PROGRESS: 62'
    & $VenvPython -m pip --isolated install --index-url https://pypi.org/simple --no-cache-dir --disable-pip-version-check --progress-bar off -r (Join-Path $PSScriptRoot "requirements-windows.txt") | ForEach-Object {
        if ($_ -match '^Installing collected packages:') { Write-Output 'SETUP_PROGRESS: 72' }
        Write-Output $_
    }
    if ($LASTEXITCODE -ne 0) { throw "Could not install the application dependencies." }
    Write-Output 'SETUP_PROGRESS: 76'
    & $VenvPython -m pip --isolated check
    if ($LASTEXITCODE -ne 0) { throw "The installed packages failed their dependency check." }
    & $VenvPython -c "import streamlit, webview, torch, monai, nibabel; from nnunetv2.inference.predict_from_raw_data import nnUNetPredictor"
    if ($LASTEXITCODE -ne 0) { throw "The installed environment failed its import check." }
    Set-Content -LiteralPath (Join-Path $RuntimeRoot "ready.txt") -Value $Flavor -Encoding ASCII
    Write-Output "SETUP: Dependencies are ready."
    Write-Output 'SETUP_PROGRESS: 80'
}
catch {
    Write-Output "Setup failed: $($_.Exception.Message)"
    exit 1
}
finally { Stop-Transcript | Out-Null }
