@echo off
rem Opens the Space Man bot. Double-click this (or the desktop shortcut).
cd /d "%~dp0"
set "PYW=%~dp0venv\Scripts\pythonw.exe"
if not exist "%PYW%" (
  echo The bot's Python environment is missing. Run install.bat first.
  pause
  exit /b 1
)
start "" "%PYW%" "%~dp0app.py"
