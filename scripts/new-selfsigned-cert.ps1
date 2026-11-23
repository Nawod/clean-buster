<#
.SYNOPSIS
  Creates a self-signed code-signing certificate for Clean Buster in your
  personal certificate store (Cert:\CurrentUser\My).

.DESCRIPTION
  A self-signed certificate proves the files were not changed after you signed
  them, but Windows SmartScreen will still show "Unknown publisher" to other
  people, because no public authority vouches for it. To remove that warning,
  buy an OV/EV code-signing certificate (or use Azure Trusted Signing) and pass
  it to sign.ps1 instead.

  The private key never leaves your certificate store and no password is needed.
  The public part is exported to assets\CleanBuster-codesign.cer so users can
  check the signature if they want.
#>
param(
    [string]$Subject = "CN=Clean Buster Project",
    [int]$Years = 3
)
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent

$existing = Get-ChildItem Cert:\CurrentUser\My -CodeSigningCert | Where-Object { $_.Subject -eq $Subject -and $_.NotAfter -gt (Get-Date) }
if ($existing) {
    Write-Host "A valid certificate already exists: $($existing[0].Thumbprint)"
    $cert = $existing[0]
} else {
    $cert = New-SelfSignedCertificate -Type CodeSigningCert -Subject $Subject `
        -KeyAlgorithm RSA -KeyLength 3072 -HashAlgorithm SHA256 `
        -CertStoreLocation Cert:\CurrentUser\My -NotAfter (Get-Date).AddYears($Years) `
        -FriendlyName "Clean Buster code signing (self-signed)"
    Write-Host "Created certificate $($cert.Thumbprint), valid until $($cert.NotAfter.ToString('yyyy-MM-dd'))"
}
$cer = Join-Path $root "assets\CleanBuster-codesign.cer"
Export-Certificate -Cert $cert -FilePath $cer -Type CERT | Out-Null
Write-Host "Public certificate exported to $cer"
Write-Host "Thumbprint: $($cert.Thumbprint)"
