@echo off
rem One-time setup for the Space Man bot on a new PC.
cd /d "%~dp0"
set "VENV=%~dp0venv"

where py >nul 2>nul && (set "PY=py -3") || (set "PY=python")
%PY% --version >nul 2>nul
if errorlevel 1 (
  echo Python is not installed. Get Python 3.13 from https://www.python.org/downloads/
  echo and tick "Add python.exe to PATH" during the install, then run this again.
  pause
  exit /b 1
)

if not exist "%VENV%\Scripts\python.exe" (
  echo Creating the bot's Python environment in %VENV% ...
  %PY% -m venv "%VENV%" || (echo Could not create the environment. & pause & exit /b 1)
)

echo Installing libraries (takes a few minutes) ...
"%VENV%\Scripts\python.exe" -m pip install --upgrade pip
"%VENV%\Scripts\python.exe" -m pip install -r requirements.lock.txt
if errorlevel 1 (
  echo Exact versions failed, installing the main libraries instead ...
  "%VENV%\Scripts\python.exe" -m pip install pymobiledevice3==11.65.0 customtkinter opencv-python av numpy pillow cryptography || (pause & exit /b 1)
)

echo.
echo Checking for the iPhone ...
"%VENV%\Scripts\pymobiledevice3.exe" usbmux list
echo.
echo If no phone is listed above: install the "Apple Devices" app from the Microsoft Store,
echo plug the iPhone in by USB, unlock it and tap Trust.
echo.
echo Done. Double-click start.bat to open the bot.
pause
