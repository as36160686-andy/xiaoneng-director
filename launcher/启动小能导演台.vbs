' 小能导演台 · 完全无窗口静默启动（无弹窗、无命令行）
Option Explicit
Dim sh, fso, dir, exe, script, py, cur, n
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
dir = Left(WScript.ScriptFullName, InStrRev(WScript.ScriptFullName, "\"))
sh.CurrentDirectory = dir
exe = dir & "XiaonengDirector.exe"
script = dir & "xiaoneng_director.py"
If fso.FileExists(exe) Then
    sh.Run """" & exe & """ --silent", 0, False
    WScript.Quit
End If
' 向上最多 8 层找 ComfyUI 的 Python：优先 .venv，其次 python_embeded，最后回退 PATH
py = ""
cur = fso.GetParentFolderName(Left(dir, Len(dir) - 1))
For n = 1 To 8
    If py = "" Then
        If fso.FileExists(cur & "\.venv\Scripts\pythonw.exe") Then py = cur & "\.venv\Scripts\pythonw.exe"
    End If
    If py = "" Then
        If fso.FileExists(cur & "\python_embeded\pythonw.exe") Then py = cur & "\python_embeded\pythonw.exe"
    End If
    If py = "" Then
        If fso.FileExists(cur & "\python_embeded\python.exe") Then py = cur & "\python_embeded\python.exe"
    End If
    If py = "" And fso.FolderExists(cur) Then cur = fso.GetParentFolderName(cur)
Next
If py = "" Then py = "pythonw.exe"
sh.Run """" & py & """ """ & script & """ --silent", 0, False
