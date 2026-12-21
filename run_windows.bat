@echo off
cd /d "%~dp0"
python --version
if errorlevel 1 (
  echo Python 3.10 or newer is required.
  pause
  exit /b 1
)
python app.py
pause
