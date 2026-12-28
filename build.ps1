# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa S.AL-Nafaai. SPDX-License-Identifier: GPL-3.0-only
param(
    [string]$PythonExe = "",
    [string]$DepsDir = ""
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot

if (-not $PythonExe) {
    $candidates = @(
        $env:GHANIMA_BUILD_PYTHON,
        (Join-Path $env:USERPROFILE ".dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"),
        "python"
    )
    foreach ($candidate in $candidates) {
        if (-not $candidate) { continue }
        if (Test-Path -LiteralPath $candidate) {
            $PythonExe = (Resolve-Path -LiteralPath $candidate).Path
            break
        }
        $command = Get-Command $candidate -ErrorAction SilentlyContinue
        if ($command -and $command.Source -notlike "*WindowsApps*") {
            $PythonExe = $command.Source
            break
        }
    }
}
if (-not $PythonExe) {
    throw "Python 3.12+ not found. Pass -PythonExe <path> or set GHANIMA_BUILD_PYTHON."
}
if (-not $DepsDir) { $DepsDir = Join-Path $root ".builddeps" }

if (-not (Test-Path -LiteralPath (Join-Path $DepsDir "PyInstaller"))) {
    New-Item -ItemType Directory -Path $DepsDir -Force | Out-Null
    & $PythonExe -m pip install --disable-pip-version-check --no-cache-dir --quiet --target $DepsDir -r (Join-Path $root "requirements-build.txt")
    if ($LASTEXITCODE -ne 0) { throw "Could not install build dependencies." }
}

$env:PYTHONPATH = $DepsDir
$extensionDir = Join-Path $root "extension"
if (-not (Test-Path -LiteralPath (Join-Path $extensionDir "manifest.json"))) {
    throw "Missing extension/manifest.json. Build the bundled Ghanima claim engine before packaging."
}
if (-not (Test-Path -LiteralPath (Join-Path $root "ensure_engine.ps1"))) {
    throw "Missing ensure_engine.ps1 next to the app. It enables the bundled engine in the browser profile."
}
$work = Join-Path $root ".buildtmp"
New-Item -ItemType Directory -Path $work -Force | Out-Null
$dist = Join-Path $work "dist"

& $PythonExe -m PyInstaller `
    --noconfirm `
    --clean `
    --onedir `
    --windowed `
    --name "Ghanima" `
    --icon (Join-Path $root "assets\icon.ico") `
    --add-data "$root\web;web" `
    --add-data "$root\assets\icon.ico;assets" `
    --version-file (Join-Path $root "version_info.txt") `
    --distpath $dist `
    --workpath (Join-Path $work "work") `
    --specpath (Join-Path $work "spec") `
    (Join-Path $root "app.py")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }

$builtDir = Join-Path $dist "Ghanima"
$targetExe = Join-Path $root "Ghanima.exe"
$targetInternal = Join-Path $root "_internal"
if (-not (Test-Path -LiteralPath (Join-Path $builtDir "Ghanima.exe"))) {
    throw "Build output is missing: $builtDir"
}
if (Test-Path -LiteralPath $targetInternal) {
    Remove-Item -LiteralPath $targetInternal -Recurse -Force
}
Copy-Item -LiteralPath (Join-Path $builtDir "Ghanima.exe") -Destination $targetExe -Force
Copy-Item -LiteralPath (Join-Path $builtDir "_internal") -Destination $targetInternal -Recurse -Force

Write-Host "Built:" $targetExe "(with _internal folder)"
