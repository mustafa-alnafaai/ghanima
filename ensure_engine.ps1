# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only
param(
    [Parameter(Mandatory = $true)][string]$ProfileDir,
    [Parameter(Mandatory = $true)][string]$ExtensionDir,
    [string]$BrowserPath = "",
    [int]$TimeoutSec = 20
)

# Ghanima engine setup helper.
# Chromium 134+ disables unpacked extensions (--load-extension) while Developer
# mode is off, and the setting lives in the MAC-protected "Secure Preferences",
# so it must be changed by the browser itself. This script starts a short
# headless Edge/Chrome with the app's own profile, opens the extensions page
# through the DevTools protocol, calls
# chrome.developerPrivate.updateProfileConfiguration({inDeveloperMode:true}),
# verifies it, closes the browser and exits 0 on success.
#
# The packaged Ghanima.exe cannot start a working Edge renderer from its frozen
# process, so it runs this helper with the normal system PowerShell instead.
# Keep this file ASCII-only: Windows PowerShell reads it as ANSI.

$ErrorActionPreference = "Stop"
$script:nextId = 0

# Remove Mark-of-the-Web from the top-level launcher files so Windows does not
# show "Open File - Security Warning" when the app comes from a downloaded zip.
# (install.ps1 does the same for the whole folder.)
try {
    $appRoot = Split-Path -Parent $ExtensionDir
    Get-ChildItem -LiteralPath $appRoot -File -ErrorAction SilentlyContinue | Unblock-File -ErrorAction SilentlyContinue
} catch { }

function Write-SetupLog([string]$message) {
    try {
        $logDir = Join-Path (Split-Path -Parent $ProfileDir) "logs"
        if (-not (Test-Path -LiteralPath $logDir)) {
            New-Item -ItemType Directory -Path $logDir -Force | Out-Null
        }
        $line = (Get-Date -Format "yyyy-MM-dd HH:mm:ss") + " " + $message
        Add-Content -LiteralPath (Join-Path $logDir "engine-setup.log") -Value $line -Encoding UTF8
    } catch { }
}

function Test-DeveloperMode {
    $prefs = Join-Path (Join-Path $ProfileDir "Default") "Secure Preferences"
    if (-not (Test-Path -LiteralPath $prefs)) { return $false }
    try {
        $data = Get-Content -LiteralPath $prefs -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($null -eq $data.extensions) { return $false }
        if ($null -eq $data.extensions.ui) { return $false }
        return ($data.extensions.ui.developer_mode -eq $true)
    } catch {
        return $false
    }
}

function Find-Browser {
    if ($BrowserPath -and (Test-Path -LiteralPath $BrowserPath)) { return $BrowserPath }
    $roots = @($env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:LOCALAPPDATA)
    $relative = @("Microsoft\Edge\Application\msedge.exe", "Google\Chrome\Application\chrome.exe")
    foreach ($root in $roots) {
        if (-not $root) { continue }
        foreach ($rel in $relative) {
            $candidate = Join-Path $root $rel
            if (Test-Path -LiteralPath $candidate) { return $candidate }
        }
    }
    return ""
}

function Invoke-DevTools {
    param(
        $Socket,
        [string]$Method,
        $Params,
        [string]$SessionId = "",
        [int]$TimeoutMs = 10000
    )
    $script:nextId++
    $id = $script:nextId
    $message = [ordered]@{ id = $id; method = $Method }
    if ($null -ne $Params) { $message["params"] = $Params }
    if ($SessionId) { $message["sessionId"] = $SessionId }
    $json = $message | ConvertTo-Json -Compress -Depth 10
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($json)
    $segment = [System.ArraySegment[byte]]::new($bytes)
    $Socket.SendAsync($segment, [System.Net.WebSockets.WebSocketMessageType]::Text, $true, [System.Threading.CancellationToken]::None).GetAwaiter().GetResult() | Out-Null
    $deadline = (Get-Date).AddMilliseconds($TimeoutMs)
    while ((Get-Date) -lt $deadline) {
        $stream = New-Object System.IO.MemoryStream
        do {
            $buffer = New-Object byte[] 65536
            $receiveSegment = [System.ArraySegment[byte]]::new($buffer)
            $result = $Socket.ReceiveAsync($receiveSegment, [System.Threading.CancellationToken]::None).GetAwaiter().GetResult()
            if ($result.MessageType -eq [System.Net.WebSockets.WebSocketMessageType]::Close) {
                throw "DevTools closed the connection"
            }
            $stream.Write($buffer, 0, $result.Count)
        } while (-not $result.EndOfMessage)
        $text = [System.Text.Encoding]::UTF8.GetString($stream.ToArray())
        $reply = $text | ConvertFrom-Json
        if ($reply.id -eq $id) {
            if ($reply.error) {
                throw ("DevTools error for " + $Method + ": " + $reply.error.message)
            }
            return $reply.result
        }
    }
    throw ("DevTools did not answer " + $Method)
}

$exitCode = 1
$proc = $null
$socket = $null
$targetId = ""
try {
    if (Test-DeveloperMode) {
        $exitCode = 0
    } else {
        $browser = Find-Browser
        if (-not $browser) { throw "No Edge/Chrome browser was found" }
        if (-not (Test-Path -LiteralPath (Join-Path $ExtensionDir "manifest.json"))) {
            throw "The bundled extension folder is missing"
        }
        if (-not (Test-Path -LiteralPath (Join-Path $ProfileDir "Default"))) {
            New-Item -ItemType Directory -Path (Join-Path $ProfileDir "Default") -Force | Out-Null
        }
        $portFile = Join-Path $ProfileDir "DevToolsActivePort"
        Remove-Item -LiteralPath $portFile -Force -ErrorAction SilentlyContinue

        $browserArgs = @(
            "--headless=new",
            "--remote-debugging-port=0",
            ('--user-data-dir="' + $ProfileDir + '"'),
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-sync",
            "--disable-background-mode",
            "--hide-crash-restore-bubble",
            "--disable-features=msEdgeFirstRunExperience,msEdgeSignin,msEdgeSidebarV2",
            ('--disable-extensions-except="' + $ExtensionDir + '"'),
            ('--load-extension="' + $ExtensionDir + '"'),
            "about:blank"
        )
        $proc = Start-Process -FilePath $browser -ArgumentList $browserArgs -PassThru -WindowStyle Hidden
        $deadline = (Get-Date).AddSeconds($TimeoutSec)
        $port = 0
        $wsPath = ""
        while ((Get-Date) -lt $deadline) {
            if ($proc.HasExited) { break }
            if (Test-Path -LiteralPath $portFile) {
                try {
                    $lines = @(Get-Content -LiteralPath $portFile -ErrorAction Stop)
                    if ($lines.Count -ge 2 -and $lines[0].Trim() -match '^\d+$') {
                        $port = [int]$lines[0].Trim()
                        $wsPath = $lines[1].Trim()
                        break
                    }
                } catch { }
            }
            Start-Sleep -Milliseconds 200
        }
        if ($port -le 0 -or -not $wsPath) {
            throw "The browser did not open a DevTools endpoint"
        }
        $socket = New-Object System.Net.WebSockets.ClientWebSocket
        $socket.ConnectAsync([Uri]("ws://127.0.0.1:" + $port + $wsPath), [System.Threading.CancellationToken]::None).GetAwaiter().GetResult() | Out-Null

        $target = Invoke-DevTools -Socket $socket -Method "Target.createTarget" -Params @{ url = "edge://extensions/" }
        $targetId = [string]$target.targetId
        if (-not $targetId) { throw "The extensions page target was not created" }
        $attached = Invoke-DevTools -Socket $socket -Method "Target.attachToTarget" -Params @{ targetId = $targetId; flatten = $true }
        $sessionId = [string]$attached.sessionId

        $expression = "(async () => { try { if (!chrome || !chrome.developerPrivate) return {ready: false}; await chrome.developerPrivate.updateProfileConfiguration({inDeveloperMode: true}); const config = await chrome.developerPrivate.getProfileConfiguration(); return {ready: true, enabled: !!(config && config.inDeveloperMode)}; } catch (error) { return {ready: true, enabled: false, error: String(error)}; } })()"
        $enabled = $false
        while ((Get-Date) -lt $deadline) {
            $eval = Invoke-DevTools -Socket $socket -Method "Runtime.evaluate" -Params @{ expression = $expression; awaitPromise = $true; returnByValue = $true } -SessionId $sessionId -TimeoutMs 8000
            $value = $eval.result.value
            if ($null -ne $value -and $value.ready -eq $true) {
                $enabled = ($value.enabled -eq $true)
                if (-not $enabled) { Write-SetupLog ("The browser refused to enable Developer mode: " + $value.error) }
                break
            }
            Start-Sleep -Milliseconds 350
        }
        try { Invoke-DevTools -Socket $socket -Method "Target.closeTarget" -Params @{ targetId = $targetId } -TimeoutMs 3000 | Out-Null } catch { }
        if ($enabled) {
            try { Invoke-DevTools -Socket $socket -Method "Browser.close" -TimeoutMs 3000 | Out-Null } catch { }
            $exitCode = 0
        }
        Write-SetupLog ("Developer mode enabled: " + $enabled)
    }
} catch {
    Write-SetupLog ("Engine setup failed: " + $_.Exception.Message)
    $exitCode = 1
} finally {
    if ($socket) { try { $socket.Dispose() } catch { } }
    if ($proc) {
        try { if (-not $proc.HasExited) { $null = $proc.WaitForExit(5000) } } catch { }
        if (-not $proc.HasExited) { try { & taskkill.exe /PID $proc.Id /T /F | Out-Null } catch { } }
    }
    try { Remove-Item -LiteralPath (Join-Path $ProfileDir "DevToolsActivePort") -Force -ErrorAction SilentlyContinue } catch { }
}
exit $exitCode
