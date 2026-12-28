' 小能导演台 · 完全无窗口静默启动（无弹窗、无命令行）
Option Explicit
Dim sh, fso, dir, exe, py, script
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
dir = Left(WScript.ScriptFullName, InStrRev(WScript.ScriptFullName, "\"))
sh.CurrentDirectory = dir
exe = dir & "XiaonengDirector.exe"
py = "D:\Comfy-Desktop\ComfyUI-Installs\ComfyUI\ComfyUI\.venv\Scripts\pythonw.exe"
script = dir & "xiaoneng_director.py"
If fso.FileExists(exe) Then
    sh.Run """" & exe & """ --silent", 0, False
ElseIf fso.FileExists(py) Then
    sh.Run """" & py & """ """ & script & """ --silent", 0, False
Else
    sh.Run "pythonw.exe """ & script & """ --silent", 0, False
End If
