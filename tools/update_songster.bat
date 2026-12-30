@echo off
rem Updates Songster to its newest version. Double-click this file.
cd /d "%~dp0.."
set PY=py
if exist .python_path set /p PY=<.python_path
"%PY%" tools\update_songster.py %*
pause
