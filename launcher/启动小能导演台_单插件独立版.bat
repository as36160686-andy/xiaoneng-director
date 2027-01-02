@echo off
rem 小能导演台 · 全插件集成版（8188；导演台相关插件已集成于 xiaoneng-director，所有 custom_nodes 正常加载；8188 已运行则直接打开）
chcp 65001 >nul
cd /d "%~dp0"
setlocal EnableDelayedExpansion
set "PY="
set "CUR=%~dp0."
for /L %%N in (1,1,8) do (
    if not defined PY if exist "!CUR!\.venv\Scripts\pythonw.exe" set "PY=!CUR!\.venv\Scripts\pythonw.exe"
    if not defined PY if exist "!CUR!\python_embeded\pythonw.exe" set "PY=!CUR!\python_embeded\pythonw.exe"
    if not defined PY if exist "!CUR!\python_embeded\python.exe" set "PY=!CUR!\python_embeded\python.exe"
    for %%I in ("!CUR!") do set "CUR=%%~fI\.."
)
if not defined PY set "PY=pythonw.exe"
start "" "%PY%" "%~dp0xiaoneng_director.py" --silent --config "%~dp0config.standalone.json"
