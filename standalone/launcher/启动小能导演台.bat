@echo off
rem 小能导演台 · 独立模式（免打包版）：用 ComfyUI 自带的 Python 运行启动器。
rem 已打包 XiaonengDirector.exe 时直接双击那个 EXE 即可，无需本脚本。
cd /d "%~dp0"
if not exist "XiaonengDirector.exe" goto py
start "" "XiaonengDirector.exe"
exit /b
:py
set "PY=D:\Comfy-Desktop\ComfyUI-Installs\ComfyUI\ComfyUI\.venv\Scripts\pythonw.exe"
if not exist "%PY%" set "PY=pythonw.exe"
start "" "%PY%" "%~dp0xiaoneng_director.py"
