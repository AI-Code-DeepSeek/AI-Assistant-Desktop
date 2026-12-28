' AI Assistant launcher (no console window):
'   1. Locate data by current Windows account (data\accounts\<account-id>); accounts are isolated.
'   2. If AI Assistant backend is already running for this Windows account, just open another app window.
'   3. Otherwise start the local backend (127.0.0.1:8765, auto-select port) and open an Edge app-mode window.
' Closing the window keeps background tasks running. To fully exit, use Settings -> About -> Quit AI Assistant,
' or run the stop batch file next to this script.
Option Explicit
Dim fso, shell, root, py, cmd, rc, localAppData, ver, exe
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
root = fso.GetParentFolderName(WScript.ScriptFullName)
shell.CurrentDirectory = root
localAppData = shell.ExpandEnvironmentStrings("%LOCALAPPDATA%")

' Prefer the Python installed for the current Windows user (3.10+, with Pillow).
py = ""
For Each ver In Array("314", "313", "312", "311", "310")
  exe = localAppData & "\Programs\Python\Python" & ver & "\pythonw.exe"
  If py = "" And fso.FileExists(exe) Then py = exe
Next

On Error Resume Next
If py <> "" Then
  cmd = """" & py & """ """ & root & "\app.py"""
  rc = shell.Run(cmd, 0, False)
End If
If Err.Number <> 0 Or py = "" Then
  Err.Clear
  rc = shell.Run("pyw.exe -3 """ & root & "\app.py""", 0, False)
End If
If Err.Number <> 0 Then
  Err.Clear
  rc = shell.Run("pythonw.exe """ & root & "\app.py""", 0, False)
End If
If Err.Number <> 0 Then
  MsgBox "Python 3.10+ was not found. Please install Python and Pillow (pip install pillow), or set the pythonw.exe path in the launcher.", vbExclamation, "AI Assistant failed to start"
End If