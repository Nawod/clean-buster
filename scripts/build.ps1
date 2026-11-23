<#
.SYNOPSIS
  Builds Clean Buster release files into dist\:
    CleanBuster.exe                         standalone app (signed)
    CleanBuster-Setup-<version>.exe         installer (signed, with signed uninstaller)
    CleanBuster-<version>-portable.zip      no-install version
    SHA256SUMS.txt                          checksums for the release page

.EXAMPLE
  .\scripts\build.ps1               # build + sign with your certificate
  .\scripts\build.ps1 -NoSign       # unsigned build (e.g. for testing)
  .\scripts\build.ps1 -PfxPath C:\certs\real.pfx   # sign with a purchased certificate (set CB_CERT_PASSWORD)
#>
param(
    [switch]$NoSign,
    [switch]$NoInstaller,
    [switch]$SkipTests,
    [string]$PfxPath,
    [string]$ProjectUrl = $(if ($env:CB_PROJECT_URL) { $env:CB_PROJECT_URL } else { "https://github.com/" })
)
# Native tools (python, pyinstaller, ISCC) write progress to stderr; in Windows PowerShell 5.1
# "Stop" would turn that into a fatal error, so each tool's exit code is checked instead.
$ErrorActionPreference = "Continue"
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root

function Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }

# 1. Isolated build environment
$py = Join-Path $root ".venv-build\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Step "Creating build environment (.venv-build)"
    python -m venv .venv-build
}
Step "Installing build requirements"
& $py -m pip install --disable-pip-version-check -q -r requirements-dev.txt
if ($LASTEXITCODE) { throw "pip install failed" }

# 2. Tests
if (-not $SkipTests) {
    Step "Running tests"
    & $py -m unittest discover -s tests -v
    if ($LASTEXITCODE) { throw "Tests failed" }
}

# 3. Icon + version resource
Step "Generating icon and version info"
$version = (& $py scripts\make_assets.py | Select-Object -Last 1).Trim()
Write-Host "Version $version"

# 4. Standalone exe
Step "Building CleanBuster.exe"
Remove-Item dist -Recurse -Force -ErrorAction SilentlyContinue
& $py -m PyInstaller --noconfirm --clean --onefile --windowed --name CleanBuster `
    --icon "$root\assets\icon.ico" --version-file "$root\build\version_info.txt" `
    --distpath "$root\dist" --workpath "$root\build\pyinstaller" --specpath "$root\build" `
    --exclude-module tkinter --exclude-module PySide6.QtNetwork --exclude-module PySide6.QtQml `
    --exclude-module PySide6.QtQuick --exclude-module PySide6.QtPdf `
    "$root\CleanBuster.pyw"
if ($LASTEXITCODE) { throw "PyInstaller failed" }

# 5. Signing
$sign = -not $NoSign
if ($sign -and -not $PfxPath) {
    $haveCert = Get-ChildItem Cert:\CurrentUser\My -CodeSigningCert |
        Where-Object { $_.Subject -eq "CN=Clean Buster Project" -and $_.NotAfter -gt (Get-Date) }
    if (-not $haveCert -and -not $env:CB_CERT_THUMBPRINT) {
        Write-Warning "No signing certificate found: building UNSIGNED. Run scripts\new-selfsigned-cert.ps1 or pass -PfxPath."
        $sign = $false
    }
}
$signScript = Join-Path $root "scripts\sign.ps1"
$signExtra = @{ Url = $ProjectUrl }
if ($PfxPath) { $signExtra.PfxPath = $PfxPath }
if ($sign) {
    Step "Signing CleanBuster.exe"
    & $signScript -Files "$root\dist\CleanBuster.exe" @signExtra 2>&1 | ForEach-Object { "    $_" }
    if ((Get-AuthenticodeSignature "$root\dist\CleanBuster.exe").SignerCertificate -eq $null) {
        throw "Signing CleanBuster.exe failed"
    }
}

# 6. Installer
if (-not $NoInstaller) {
    $iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
              "$env:ProgramFiles\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $iscc) { throw "Inno Setup 6 not found. Install it: winget install JRSoftware.InnoSetup" }
    Step "Building installer"
    $isccArgs = @("/Q", "/DAppVersion=$version", "/DAppUrl=$ProjectUrl")
    if ($sign) {
        $pfxArg = if ($PfxPath) { " -PfxPath `$q$PfxPath`$q" } else { "" }
        $isccArgs += "/DSIGN=1"
        $isccArgs += "/Scbsign=powershell.exe -NoProfile -ExecutionPolicy Bypass -File `$q$signScript`$q -Url $ProjectUrl$pfxArg `$f"
    }
    & $iscc @isccArgs "$root\installer\CleanBuster.iss"
    if ($LASTEXITCODE) { throw "Inno Setup failed" }
}

# 7. Portable zip + checksums
Step "Packing portable zip"
$stage = Join-Path $root "build\portable\CleanBuster"
Remove-Item (Split-Path $stage) -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory $stage | Out-Null
Copy-Item dist\CleanBuster.exe, README.md $stage
Copy-Item LICENSE "$stage\LICENSE.txt"
Compress-Archive -Path $stage -DestinationPath "dist\CleanBuster-$version-portable.zip" -Force

Get-ChildItem dist -File | Where-Object Name -ne "SHA256SUMS.txt" | ForEach-Object {
    "{0}  {1}" -f (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower(), $_.Name
} | Set-Content dist\SHA256SUMS.txt -Encoding ascii

Step "Done"
Get-ChildItem dist -File | Select-Object Name, @{n = "MB"; e = { [math]::Round($_.Length / 1MB, 1) } } | Format-Table -AutoSize
