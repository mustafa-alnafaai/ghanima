# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only
#
# Uninstaller for the portable app. install.ps1 only creates shortcuts, so this
# script removes the desktop and Start Menu shortcuts, deletes the per-run
# bridge token and (with -RemoveData) the local data folder.
# Keep this file ASCII-only: Windows PowerShell reads it as ANSI.
[CmdletBinding()]
param(
    [switch]$RemoveData,
    [switch]$NoDesktop,
    [switch]$NoStartMenu,
    [string]$DesktopDir = "",
    [string]$ProgramsDir = ""
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
if (-not $DesktopDir) { $DesktopDir = [Environment]::GetFolderPath("Desktop") }
if (-not $ProgramsDir) { $ProgramsDir = [Environment]::GetFolderPath("Programs") }
if (-not $DesktopDir) { $DesktopDir = Join-Path $env:USERPROFILE "Desktop" }
if (-not $ProgramsDir) { $ProgramsDir = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs" }

# The Arabic shortcut name is built from code points so this script stays ASCII
# and works in Windows PowerShell 5.1 regardless of the file encoding.
$arabicName = ([string][char]0x063A + [char]0x0646 + [char]0x064A + [char]0x0645 + [char]0x0629) + ".lnk"

function Test-GhanimaRunning {
    $runtime = Join-Path $root "data\runtime.json"
    if (-not (Test-Path -LiteralPath $runtime)) { return $false }
    try {
        $info = Get-Content -LiteralPath $runtime -Raw -Encoding UTF8 | ConvertFrom-Json
    } catch {
        return $false
    }
    if (-not ($info.pid -and $info.port -and $info.token)) { return $false }
    # A frozen app runs from this folder. A source run is python.exe; for both,
    # the local server answers /api/ping with the per-run token.
    try {
        $proc = Get-Process -Id ([int]$info.pid) -ErrorAction SilentlyContinue
        if ($proc -and $proc.Path) {
            $procPath = [System.IO.Path]::GetFullPath($proc.Path)
            $rootPath = [System.IO.Path]::GetFullPath($root).TrimEnd('\') + '\'
            if ($procPath.StartsWith($rootPath, [System.StringComparison]::OrdinalIgnoreCase)) { return $true }
        }
    } catch { }
    try {
        $reply = Invoke-RestMethod -Uri ("http://127.0.0.1:" + [string]$info.port + "/api/ping") `
            -Headers @{ "X-App-Token" = [string]$info.token } -TimeoutSec 2 -ErrorAction Stop
        if ($reply -and $reply.ok) { return $true }
    } catch { }
    return $false
}

function Get-GhanimaIconInfo {
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $normalized = [System.IO.Path]::GetFullPath($root).TrimEnd('\').ToLowerInvariant()
        $hashBytes = $sha.ComputeHash([System.Text.Encoding]::UTF8.GetBytes($normalized))
        $tag = ([System.BitConverter]::ToString($hashBytes) -replace '-', '').Substring(0, 8).ToLowerInvariant()
    } finally {
        $sha.Dispose()
    }
    $iconDir = Join-Path $env:LOCALAPPDATA "Ghanima\icons"
    return @{ Dir = $iconDir; Path = (Join-Path $iconDir ("icon-" + $tag + ".ico")) }
}

$running = Test-GhanimaRunning
if ($running) {
    Write-Host "Ghanima is still running from this folder."
    Write-Host "Close every Ghanima window before removing its data or per-run token."
}

# ---------------------------------------------------------------- shortcuts
if (-not $NoDesktop) {
    $shortcut = Join-Path $DesktopDir $arabicName
    if (Test-Path -LiteralPath $shortcut) {
        Remove-Item -LiteralPath $shortcut -Force
        Write-Host ("Removed desktop shortcut: " + $shortcut)
    } else {
        Write-Host ("Desktop shortcut not found (already removed): " + $shortcut)
    }
}

if (-not $NoStartMenu) {
    $menuFolder = Join-Path $ProgramsDir "Ghanima"
    $shortcut = Join-Path $menuFolder $arabicName
    if (Test-Path -LiteralPath $shortcut) {
        Remove-Item -LiteralPath $shortcut -Force
        Write-Host ("Removed Start Menu shortcut: " + $shortcut)
    } else {
        Write-Host ("Start Menu shortcut not found (already removed): " + $shortcut)
    }
    if (Test-Path -LiteralPath $menuFolder) {
        $left = @(Get-ChildItem -LiteralPath $menuFolder -Force -ErrorAction SilentlyContinue)
        if ($left.Count -eq 0) {
            Remove-Item -LiteralPath $menuFolder -Force
            Write-Host ("Removed empty Start Menu folder: " + $menuFolder)
        } else {
            Write-Host ("Start Menu folder kept because it contains other files: " + $menuFolder)
        }
    }
}

# ---------------------------------------------------------------- shortcut icon
if (-not ($NoDesktop -and $NoStartMenu)) {
    try {
        $iconInfo = Get-GhanimaIconInfo
        if (Test-Path -LiteralPath $iconInfo.Path) {
            Remove-Item -LiteralPath $iconInfo.Path -Force -ErrorAction Stop
            Write-Host ("Removed shortcut icon: " + $iconInfo.Path)
        }
        if (Test-Path -LiteralPath $iconInfo.Dir) {
            $leftIcons = @(Get-ChildItem -LiteralPath $iconInfo.Dir -Force -ErrorAction SilentlyContinue)
            if ($leftIcons.Count -eq 0) {
                Remove-Item -LiteralPath $iconInfo.Dir -Force
                $parentIconDir = Split-Path -Parent $iconInfo.Dir
                if (Test-Path -LiteralPath $parentIconDir) {
                    $leftParent = @(Get-ChildItem -LiteralPath $parentIconDir -Force -ErrorAction SilentlyContinue)
                    if ($leftParent.Count -eq 0) { Remove-Item -LiteralPath $parentIconDir -Force }
                }
            }
        }
    } catch {
        Write-Host ("Could not remove the shortcut icon: " + $_.Exception.Message)
    }
}

# ---------------------------------------------------------------- runtime token
if (-not $running) {
    $extensionDir = Join-Path $root "extension"
    foreach ($name in @("bridge-secret.json", "bridge-secret.json.tmp")) {
        $tokenFile = Join-Path $extensionDir $name
        if (Test-Path -LiteralPath $tokenFile) {
            Remove-Item -LiteralPath $tokenFile -Force -ErrorAction SilentlyContinue
        }
    }
}

# ---------------------------------------------------------------- data
$dataDir = Join-Path $root "data"
if ($RemoveData) {
    if ($running) {
        throw "Ghanima is running. Close all its windows, then run uninstall.ps1 -RemoveData again."
    }
    if (Test-Path -LiteralPath $dataDir) {
        $rootPath = (Resolve-Path -LiteralPath $root).Path.TrimEnd('\') + '\'
        $resolvedData = (Resolve-Path -LiteralPath $dataDir).Path
        if (-not $resolvedData.StartsWith($rootPath, [System.StringComparison]::OrdinalIgnoreCase)) {
            throw "Refusing to remove a data folder outside the app folder: $resolvedData"
        }
        try {
            Remove-Item -LiteralPath $resolvedData -Recurse -Force -ErrorAction Stop
            Write-Host ("Removed data folder: " + $resolvedData)
        } catch {
            throw ("Could not remove the data folder. Close every Ghanima and Edge window that uses it, then run uninstall.ps1 -RemoveData again. Details: " + $_.Exception.Message)
        }
    } else {
        Write-Host "No data folder was found (nothing to remove)."
    }
} else {
    if (Test-Path -LiteralPath $dataDir) {
        Write-Host ("Data kept at: " + $dataDir)
        Write-Host "  It contains library.json, logs and the browser profile with store sessions. Never share it."
        Write-Host "  Run uninstall.ps1 -RemoveData to delete it (close Ghanima first)."
    }
}

Write-Host ""
Write-Host "Uninstall steps finished. The portable app folder itself was kept."
Write-Host ("Delete this folder when you no longer need it: " + $root)
if ($running) {
    Write-Host "Note: the app was running, so data and the bridge token were left in place. Close it and run this script again."
}
