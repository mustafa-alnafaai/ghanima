' Ghanima - automatic free-game claimer.
' Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only
Option Explicit

' Ghanima desktop entry point.
' 1. Runs ensure_engine.ps1 with the system PowerShell (one-time, invisible) so
'    the dedicated Edge/Chrome profile has Developer mode on and keeps the
'    bundled unpacked claim engine enabled.
' 2. Starts the background engine (server only) and waits until it answers.
' 3. Opens the dashboard in the dedicated Edge/Chrome app window with the
'    bundled auto-claim extension loaded.

Dim fso, shell, baseDir, exePath, dataDir, runtimePath, profileDir, extensionDir
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

baseDir = fso.GetParentFolderName(WScript.ScriptFullName)
exePath = fso.BuildPath(baseDir, "Ghanima.exe")
dataDir = fso.BuildPath(baseDir, "data")
runtimePath = fso.BuildPath(dataDir, "runtime.json")
profileDir = fso.BuildPath(dataDir, ".browser-profile")
extensionDir = fso.BuildPath(baseDir, "extension")

If Not fso.FileExists(exePath) Then
    MsgBox "Ghanima.exe was not found in the app folder.", vbCritical, "Ghanima"
    WScript.Quit 1
End If

If Not fso.FolderExists(dataDir) Then fso.CreateFolder dataDir
If Not fso.FolderExists(profileDir) Then fso.CreateFolder profileDir
If Not fso.FileExists(fso.BuildPath(profileDir, "First Run")) Then
    Dim firstRunMarker
    Set firstRunMarker = fso.CreateTextFile(fso.BuildPath(profileDir, "First Run"), True)
    firstRunMarker.Close
End If

Dim browserPath, helperPath, helperCmd
browserPath = FindBrowser()
helperPath = fso.BuildPath(baseDir, "ensure_engine.ps1")
If Len(browserPath) > 0 And fso.FileExists(helperPath) Then
    helperCmd = "powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden" & _
        " -File " & Quote(helperPath) & _
        " -ProfileDir " & Quote(profileDir) & _
        " -ExtensionDir " & Quote(extensionDir) & _
        " -BrowserPath " & Quote(browserPath) & _
        " -TimeoutSec 20"
    On Error Resume Next
    shell.Run helperCmd, 0, True
    Err.Clear
    On Error GoTo 0
End If

shell.CurrentDirectory = baseDir
shell.Run Chr(34) & exePath & Chr(34) & " --no-browser", 0, False

Dim url, ok, deadline, http
Set http = CreateObject("MSXML2.XMLHTTP")
deadline = DateAdd("s", 60, Now)

Do
    url = ReadRuntimeUrl(runtimePath)
    ok = False
    If Len(url) > 0 Then
        On Error Resume Next
        http.Open "GET", url, False
        http.Send
        If Err.Number = 0 Then
            If http.Status = 200 Then ok = True
        End If
        Err.Clear
        On Error GoTo 0
    End If
    If ok Then Exit Do
    WScript.Sleep 300
Loop While Now < deadline

If Not ok Then
    MsgBox "Ghanima could not start its local service." & vbCrLf & _
           "Check the log in data\logs\app.log and try again.", vbCritical, "Ghanima"
    WScript.Quit 1
End If

Dim commandLine, extensionArgs
extensionArgs = ""
If fso.FileExists(fso.BuildPath(extensionDir, "manifest.json")) Then
    extensionArgs = " --disable-extensions-except=" & Chr(34) & extensionDir & Chr(34) & _
                    " --load-extension=" & Chr(34) & extensionDir & Chr(34)
End If

If Len(browserPath) > 0 Then
    commandLine = Chr(34) & browserPath & Chr(34) & " --app=" & url & _
        " --user-data-dir=" & Chr(34) & profileDir & Chr(34) & _
        " --window-size=1260,780 --no-first-run --no-default-browser-check" & _
        " --disable-sync --disable-background-mode --hide-crash-restore-bubble" & _
        " --disable-features=msEdgeFirstRunExperience,msEdgeSignin,msEdgeSidebarV2" & _
        extensionArgs
    shell.Run commandLine, 1, False
Else
    ' No Chromium browser found: use whatever browser Windows has as default.
    shell.Run url, 1, False
End If

Function Quote(value)
    Quote = Chr(34) & value & Chr(34)
End Function

Function ReadRuntimeUrl(path)
    On Error Resume Next
    Dim text, handle, token, startPos, endPos
    ReadRuntimeUrl = ""
    If Not fso.FileExists(path) Then Exit Function
    Set handle = fso.OpenTextFile(path, 1)
    If Err.Number <> 0 Then Exit Function
    text = handle.ReadAll
    handle.Close
    token = """url"": """
    startPos = InStr(1, text, token, vbTextCompare)
    If startPos = 0 Then Exit Function
    startPos = startPos + Len(token)
    endPos = InStr(startPos, text, Chr(34))
    If endPos > startPos Then ReadRuntimeUrl = Mid(text, startPos, endPos - startPos)
End Function

Function FindBrowser()
    Dim candidates, i, candidate
    candidates = Array( _
        shell.ExpandEnvironmentStrings("%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"), _
        shell.ExpandEnvironmentStrings("%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"), _
        shell.ExpandEnvironmentStrings("%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe"), _
        shell.ExpandEnvironmentStrings("%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"), _
        shell.ExpandEnvironmentStrings("%ProgramFiles%\Google\Chrome\Application\chrome.exe"), _
        shell.ExpandEnvironmentStrings("%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"))
    FindBrowser = ""
    For i = 0 To UBound(candidates)
        candidate = candidates(i)
        If fso.FileExists(candidate) Then
            FindBrowser = candidate
            Exit Function
        End If
    Next
End Function
