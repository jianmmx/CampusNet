@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
  echo Install Python 3.12 x64 with the Windows Python Launcher first.
  goto fail
)
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv
  if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m unittest -v
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onefile --windowed --name CampusNet --icon "assets\CampusNet.ico" --hidden-import winreg desktop.py
if errorlevel 1 goto fail
echo.
echo Build complete: dist\CampusNet.exe
pause
exit /b 0
:fail
echo.
echo Build failed. Review the error above.
pause
exit /b 1
