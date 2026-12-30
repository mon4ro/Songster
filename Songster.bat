@echo off
rem Starts Songster: double-click this file. The first time, it sets Songster up first.
cd /d "%~dp0"
if not exist .python_path (
  echo Songster is not set up on this PC yet, so the setup starts first.
  call tools\setup_wizard.bat -FromStart
  if not exist .python_path exit /b 1
)
set /p PY=<.python_path
"%PY%" tools\start_songster.py --allow-clicking %*
pause
