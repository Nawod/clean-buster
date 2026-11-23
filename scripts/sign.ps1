<#
.SYNOPSIS
  Signs files with Authenticode (SHA-256 + RFC 3161 timestamp).

.DESCRIPTION
  Certificate is chosen in this order:
    1. -PfxPath (password read from the CB_CERT_PASSWORD environment variable)
    2. -Thumbprint, or the CB_CERT_THUMBPRINT environment variable
    3. The newest valid "CN=Clean Buster Project" code-signing certificate in
       Cert:\CurrentUser\My (created by new-selfsigned-cert.ps1)

.EXAMPLE
  .\scripts\sign.ps1 dist\CleanBuster.exe
.EXAMPLE
  $env:CB_CERT_PASSWORD = "<your pfx password>"; .\scripts\sign.ps1 dist\*.exe -PfxPath C:\certs\mycert.pfx
#>
param(
    [Parameter(Mandatory = $true, Position = 0)][string[]]$Files,
    [string]$PfxPath,
    [string]$Thumbprint = $env:CB_CERT_THUMBPRINT,
    [string]$Subject = "CN=Clean Buster Project",
    [string]$TimestampUrl = "http://timestamp.digicert.com",
    [string]$Description = "Clean Buster",
    [string]$Url = "https://github.com/"
)
$ErrorActionPreference = "Stop"

function Find-SignTool {
    $cmd = Get-Command signtool.exe -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $kits = "${env:ProgramFiles(x86)}\Windows Kits\10\bin"
    $hit = Get-ChildItem $kits -Recurse -Filter signtool.exe -ErrorAction SilentlyContinue |
        Sort-Object { $_.FullName -match '\\x64\\' }, FullName | Select-Object -Last 1
    if (-not $hit) { throw "signtool.exe not found. Install the Windows SDK (Signing Tools for Desktop Apps)." }
    return $hit.FullName
}

$signtool = Find-SignTool
$signArgs = @("sign", "/fd", "SHA256", "/tr", $TimestampUrl, "/td", "SHA256", "/d", $Description, "/du", $Url)

if ($PfxPath) {
    if (-not $env:CB_CERT_PASSWORD) { throw "Set CB_CERT_PASSWORD to the .pfx password first." }
    $signArgs += @("/f", $PfxPath, "/p", $env:CB_CERT_PASSWORD)
} else {
    if (-not $Thumbprint) {
        $cert = Get-ChildItem Cert:\CurrentUser\My -CodeSigningCert |
            Where-Object { $_.Subject -eq $Subject -and $_.NotAfter -gt (Get-Date) } |
            Sort-Object NotAfter -Descending | Select-Object -First 1
        if (-not $cert) { throw "No code-signing certificate found. Run scripts\new-selfsigned-cert.ps1 or pass -PfxPath." }
        $Thumbprint = $cert.Thumbprint
    }
    $signArgs += @("/sha1", $Thumbprint, "/s", "My")
}

$targets = foreach ($f in $Files) { Resolve-Path $f | ForEach-Object { $_.Path } }
foreach ($t in $targets) {
    & $signtool @signArgs $t
    if ($LASTEXITCODE -ne 0) {
        # Timestamp servers are sometimes busy: retry once with another one.
        $retry = $signArgs.Clone(); $retry[4] = "http://timestamp.sectigo.com"
        & $signtool @retry $t
        if ($LASTEXITCODE -ne 0) { throw "Signing failed for $t" }
    }
    Write-Host "Signed $t"
}
