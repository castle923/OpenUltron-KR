@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONPATH=%CD%\src"
set "HF_HUB_OFFLINE=1"
start "" ".venv\Scripts\pythonw.exe" -m ultron.korean_hud
if errorlevel 1 pause
