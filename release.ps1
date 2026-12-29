# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only
param(
    [string]$Version = "2.4.0",
    [switch]$SkipBuild,
    [string]$PfxPath = "",
    [string]$PfxPassword = ""
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
if (-not $PfxPath -and $env:GHANIMA_PFX_PATH) { $PfxPath = $env:GHANIMA_PFX_PATH }
if (-not $PfxPassword -and $env:GHANIMA_PFX_PASSWORD) { $PfxPassword = $env:GHANIMA_PFX_PASSWORD }

if (-not $SkipBuild) {
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root "build.ps1")
    if ($LASTEXITCODE -ne 0) { throw "build.ps1 failed." }
}

$required = @(
    "Ghanima.exe", "_internal", "extension", "extension-source", "ensure_engine.ps1",
    "launch.vbs", "install.ps1", "uninstall.ps1", "README.md", "README.ar.md", "LICENSE",
    "SECURITY.md", "PRIVACY.md", "CODE_SIGNING_POLICY.md", "CHANGELOG.md", "docs",
    "tools\make_sbom.py"
)
foreach ($item in $required) {
    if (-not (Test-Path -LiteralPath (Join-Path $root $item))) {
        throw "Missing release input: $item"
    }
}
if (-not (Test-Path -LiteralPath (Join-Path $root "extension\manifest.json"))) {
    throw "Missing built extension."
}

$releaseDir = Join-Path $root "release"
$stage = Join-Path $releaseDir "Ghanima-$Version-win64"
if (Test-Path -LiteralPath $stage) {
    $resolved = (Resolve-Path -LiteralPath $stage).Path
    if (-not $resolved.StartsWith($releaseDir)) { throw "Refusing to remove $resolved" }
    Remove-Item -LiteralPath $resolved -Recurse -Force
}
New-Item -ItemType Directory -Path $stage -Force | Out-Null

foreach ($file in @("Ghanima.exe", "ensure_engine.ps1", "launch.vbs", "install.ps1", "uninstall.ps1",
        "README.md", "README.ar.md", "LICENSE", "SECURITY.md", "PRIVACY.md",
        "CODE_SIGNING_POLICY.md", "CHANGELOG.md")) {
    Copy-Item -LiteralPath (Join-Path $root $file) -Destination (Join-Path $stage $file) -Force
}
foreach ($dir in @("_internal", "extension", "docs", "assets")) {
    Copy-Item -LiteralPath (Join-Path $root $dir) -Destination (Join-Path $stage $dir) -Recurse -Force
}
# Corresponding GPL source of the bundled engine fork, without development build output.
$sourceStage = Join-Path $stage "extension-source"
New-Item -ItemType Directory -Path $sourceStage | Out-Null
& robocopy.exe (Join-Path $root "extension-source") $sourceStage /E /XD node_modules dist .wxt /XF bridge-secret.json bridge-secret.json.tmp /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { throw "Could not copy the extension source." }

# Runtime-only files must never ship.
Get-ChildItem -LiteralPath (Join-Path $stage "extension") -Filter "bridge-secret.json*" -ErrorAction SilentlyContinue |
    Remove-Item -Force
if (Test-Path -LiteralPath (Join-Path $stage "data")) { Remove-Item -LiteralPath (Join-Path $stage "data") -Recurse -Force }
Get-ChildItem -LiteralPath $stage -Recurse -Directory -Filter "__pycache__" -ErrorAction SilentlyContinue |
    Remove-Item -Recurse -Force

# SBOM (CycloneDX): generated from the npm lockfile and pinned Python build
# requirements, shipped both inside the ZIP and as a separate release asset.
$sbomPython = $env:GHANIMA_BUILD_PYTHON
if (-not $sbomPython) {
    $sbomCommand = Get-Command python -ErrorAction SilentlyContinue
    if ($sbomCommand -and $sbomCommand.Source -notlike "*WindowsApps*") {
        $sbomPython = $sbomCommand.Source
    }
}
if (-not $sbomPython) { throw "Python 3.12+ not found for SBOM generation. Set GHANIMA_BUILD_PYTHON." }
$sbomPath = Join-Path $releaseDir "Ghanima-$Version-win64.cdx.json"
& $sbomPython (Join-Path $root "tools\make_sbom.py") --version $Version --output $sbomPath
if ($LASTEXITCODE -ne 0) { throw "SBOM generation failed." }
Copy-Item -LiteralPath $sbomPath -Destination (Join-Path $stage "SBOM.cdx.json") -Force

$zipPath = Join-Path $releaseDir "Ghanima-$Version-win64.zip"
if (Test-Path -LiteralPath $zipPath) { Remove-Item -LiteralPath $zipPath -Force }

# Optional Authenticode signing of the packaged exe. A real CA-issued code
# signing certificate (or SignPath Foundation for OSS builds) is required for
# a verified publisher to show
# on other PCs; a self-signed test certificate only works on machines that
# explicitly trust it. Pass -PfxPath/-PfxPassword or set GHANIMA_PFX_PATH /
# GHANIMA_PFX_PASSWORD. Timestamping keeps the signature valid after expiry.
$stageExe = Join-Path $stage "Ghanima.exe"
if ($PfxPath) {
    if (-not (Test-Path -LiteralPath $PfxPath)) { throw "Signing certificate not found: $PfxPath" }
    $cert = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new(
        $PfxPath,
        $PfxPassword,
        [System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::EphemeralKeySet
    )
    if (-not $cert.HasPrivateKey) { throw "The signing certificate has no private key." }
    $signature = Set-AuthenticodeSignature -LiteralPath $stageExe -Certificate $cert -HashAlgorithm SHA256 -TimestampServer "http://timestamp.digicert.com"
    if ($signature.Status -ne "Valid") {
        throw ("Code signing produced status '" + $signature.Status + "': " + $signature.StatusMessage + " (a CA-issued certificate is needed for a trusted signature).")
    }
    Write-Host ("Signed Ghanima.exe: " + $cert.Subject + " (" + $cert.Thumbprint + ")")
} else {
    $existingSignature = Get-AuthenticodeSignature -LiteralPath $stageExe
    if ($existingSignature.Status -eq "Valid") {
        Write-Host ("Ghanima.exe is already signed: " + $existingSignature.SignerCertificate.Subject)
    } else {
        Write-Host "Code signing skipped: Windows will show 'Unknown Publisher' for this unsigned exe."
    }
}

# Build the ZIP entry names ourselves with forward slashes. Older .NET
# Framework builds of ZipFile.CreateFromDirectory write backslashes on Windows,
# which is not a portable ZIP path (and broke the CI archive check).
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$stageFull = (Resolve-Path -LiteralPath $stage).Path.TrimEnd('\')
$baseName = Split-Path -Leaf $stageFull
$prefix = $stageFull + '\'
$archive = [System.IO.Compression.ZipFile]::Open($zipPath, [System.IO.Compression.ZipArchiveMode]::Create)
try {
    $stageFiles = Get-ChildItem -LiteralPath $stageFull -Recurse -File | Sort-Object FullName
    foreach ($stageFile in $stageFiles) {
        $relative = $stageFile.FullName.Substring($prefix.Length).Replace('\', '/')
        $entryName = $baseName + '/' + $relative
        [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
            $archive, $stageFile.FullName, $entryName,
            [System.IO.Compression.CompressionLevel]::Optimal
        ) | Out-Null
    }
} finally {
    $archive.Dispose()
}

$lines = @(
    ("{0}  Ghanima-{1}-win64.zip" -f (Get-FileHash -LiteralPath $zipPath -Algorithm SHA256).Hash.ToLower(), $Version),
    ("{0}  Ghanima-{1}-win64/Ghanima.exe" -f (Get-FileHash -LiteralPath (Join-Path $stage "Ghanima.exe") -Algorithm SHA256).Hash.ToLower(), $Version),
    ("{0}  Ghanima-{1}-win64.cdx.json" -f (Get-FileHash -LiteralPath $sbomPath -Algorithm SHA256).Hash.ToLower(), $Version)
)
$lines | Set-Content -LiteralPath (Join-Path $releaseDir "SHA256SUMS.txt") -Encoding ASCII
Write-Host "Built release:"
Write-Host " " $zipPath
Write-Host " " (Join-Path $releaseDir "SHA256SUMS.txt")
Write-Host "Portable folder:"
Write-Host " " $stage

# robocopy returns 1/2/3 for success (files copied/extra files); do not let a
# non-zero native exit code become the exit code of the release script.
exit 0
