@echo off
rem Starts Songster. Double-click this file.
cd /d "%~dp0"
if not exist .python_path (
  echo Songster is not set up on this PC yet. Double-click setup_wizard.bat first.
  pause
  exit /b 1
)
set /p PY=<.python_path
"%PY%" start_songster.py --allow-clicking %*
pause
