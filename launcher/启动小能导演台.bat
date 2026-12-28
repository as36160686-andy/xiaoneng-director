@echo off
rem 小能导演台 · 静默启动（无弹窗、无命令行窗口）
rem 推荐直接双击 XiaonengDirector.exe 或 启动小能导演台.vbs，本脚本仅作兼容入口。
cd /d "%~dp0"
if exist "XiaonengDirector.exe" (
    start "" "XiaonengDirector.exe" --silent
    exit /b
)
set "PY=D:\Comfy-Desktop\ComfyUI-Installs\ComfyUI\ComfyUI\.venv\Scripts\pythonw.exe"
if not exist "%PY%" set "PY=pythonw.exe"
start "" "%PY%" "%~dp0xiaoneng_director.py" --silent
