# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only
param(
    [switch]$NoDesktop,
    [switch]$NoStartMenu
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$exe = Join-Path $root "Ghanima.exe"
$launcher = Join-Path $root "launch.vbs"
if (-not (Test-Path -LiteralPath $exe)) { throw "Ghanima.exe was not found next to install.ps1." }
if (-not (Test-Path -LiteralPath $launcher)) { throw "launch.vbs was not found next to install.ps1." }

# Strip Mark-of-the-Web from files extracted from an internet download so
# Windows stops showing "Open File - Security Warning" for this copy.
try {
    Get-ChildItem -LiteralPath $root -Recurse -File -ErrorAction SilentlyContinue | Unblock-File -ErrorAction SilentlyContinue
} catch { }

# Explorer can fail to resolve a shortcut icon whose path is long and deep in a
# synced folder (for example OneDrive Documents). The app's embedded icon is
# fine; the shortcut's IconLocation is the problem. Copy the icon to a short,
# per-copy file under LocalAppData and point the shortcuts at that file.
function Get-GhanimaIconFile {
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $normalized = [System.IO.Path]::GetFullPath($root).TrimEnd('\').ToLowerInvariant()
        $hashBytes = $sha.ComputeHash([System.Text.Encoding]::UTF8.GetBytes($normalized))
        $tag = ([System.BitConverter]::ToString($hashBytes) -replace '-', '').Substring(0, 8).ToLowerInvariant()
    } finally {
        $sha.Dispose()
    }
    $iconDir = Join-Path $env:LOCALAPPDATA "Ghanima\icons"
    if (-not (Test-Path -LiteralPath $iconDir)) {
        New-Item -ItemType Directory -Path $iconDir -Force | Out-Null
    }
    $iconFile = Join-Path $iconDir ("icon-" + $tag + ".ico")
    $sourceIcon = Join-Path $root "assets\icon.ico"
    if (-not (Test-Path -LiteralPath $sourceIcon)) { throw "assets\icon.ico was not found next to install.ps1." }
    Copy-Item -LiteralPath $sourceIcon -Destination $iconFile -Force
    return $iconFile
}

$iconFile = ""
if (-not ($NoDesktop -and $NoStartMenu)) {
    $iconFile = Get-GhanimaIconFile
    Write-Host ("Shortcut icon: " + $iconFile)
}

$shell = New-Object -ComObject WScript.Shell
function New-GhanimaShortcut([string]$targetPath) {
    $folder = Split-Path -Path $targetPath -Parent
    if (-not (Test-Path -LiteralPath $folder)) { New-Item -ItemType Directory -Path $folder -Force | Out-Null }
    # WScript.Shell cannot save a shortcut whose path contains Arabic on some
    # systems (it converts it to '?'). Save under an ASCII name, then rename
    # with .NET, which is fully Unicode.
    $temp = Join-Path $folder ("Ghanima-" + [guid]::NewGuid().ToString("N") + ".lnk")
    $shortcut = $shell.CreateShortcut($temp)
    $shortcut.TargetPath = Join-Path $env:WINDIR "System32\wscript.exe"
    $shortcut.Arguments = '"' + $launcher + '"'
    $shortcut.WorkingDirectory = $root
    $shortcut.IconLocation = $iconFile + ",0"
    $shortcut.Description = "Ghanima - automatic free game claimer by Mustafa Saad Mutashar Al-Nafaai"
    $shortcut.WindowStyle = 1
    $shortcut.Save()
    if (Test-Path -LiteralPath $targetPath) { Remove-Item -LiteralPath $targetPath -Force }
    [System.IO.File]::Move($temp, $targetPath)
}

$arabicName = ([string][char]0x063A + [char]0x0646 + [char]0x064A + [char]0x0645 + [char]0x0629) + ".lnk"
if (-not $NoDesktop) {
    $desktop = [Environment]::GetFolderPath("Desktop")
    New-GhanimaShortcut (Join-Path $desktop $arabicName)
    Write-Host ("Desktop shortcut created: " + $arabicName)
}
if (-not $NoStartMenu) {
    $programs = [Environment]::GetFolderPath("Programs")
    $menuFolder = Join-Path $programs "Ghanima"
    New-GhanimaShortcut (Join-Path $menuFolder $arabicName)
    Write-Host ("Start Menu shortcut created: " + (Join-Path $menuFolder $arabicName))
}
Write-Host "Open Ghanima from its shortcut. First run needs one store sign-in."
Write-Host "Data stays in this folder (data\). Do not share the data folder."
