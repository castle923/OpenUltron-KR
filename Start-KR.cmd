@echo off
setlocal
set "PYTHONUTF8=1"
cd /d "%~dp0"
set "PYTHONPATH=%CD%\src"
".venv\Scripts\python.exe" -m ultron.server.korean %*
