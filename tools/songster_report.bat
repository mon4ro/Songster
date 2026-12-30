@echo off
rem Makes a report of what is wrong, for whoever helps you with Songster.
cd /d "%~dp0.."
set PY=py
if exist .python_path set /p PY=<.python_path
"%PY%" tools\songster_report.py %*
pause
