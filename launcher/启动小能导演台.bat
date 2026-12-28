@echo off
rem Xiaoneng Director - silent launch entry (compatibility; prefer .vbs or XiaonengDirector.exe)
cd /d "%~dp0"
if exist "XiaonengDirector.exe" (
    start "" "XiaonengDirector.exe" --silent
    exit /b
)
setlocal EnableDelayedExpansion
rem Walk upwards (max 8 levels) looking for ComfyUI python: .venv first, then python_embeded
set "PY="
set "CUR=%~dp0."
for /L %%N in (1,1,8) do (
    if not defined PY if exist "!CUR!\.venv\Scripts\pythonw.exe" set "PY=!CUR!\.venv\Scripts\pythonw.exe"
    if not defined PY if exist "!CUR!\python_embeded\pythonw.exe" set "PY=!CUR!\python_embeded\pythonw.exe"
    if not defined PY if exist "!CUR!\python_embeded\python.exe" set "PY=!CUR!\python_embeded\python.exe"
    for %%I in ("!CUR!") do set "CUR=%%~fI\.."
)
if not defined PY set "PY=pythonw.exe"
start "" "%PY%" "%~dp0xiaoneng_director.py" --silent
