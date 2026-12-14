@echo off
setlocal
cd /d "%~dp0"
if not exist ".build-venv\Scripts\python.exe" (
  echo Creating build environment...
  py -3.11 -m venv .build-venv
  if errorlevel 1 (
    echo Python 3.11 x64 was not found.
    pause
    exit /b 1
  )
)
".build-venv\Scripts\python.exe" -m pip install -r requirements-build.txt
if errorlevel 1 (
  echo Build dependencies installation failed.
  pause
  exit /b 1
)
".build-venv\Scripts\python.exe" tools\generate_icons.py
if errorlevel 1 (
  echo Icon generation failed.
  pause
  exit /b 1
)
".build-venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onefile --noconsole --name ClassroomCloud --icon assets\classroom-cloud.ico --add-data "server/static;server/static" --add-data "assets\classroom-cloud.ico;assets" --collect-submodules fastapi --collect-submodules uvicorn --collect-submodules multipart --collect-all pystray launcher.py
if errorlevel 1 (
  echo EXE build failed.
  pause
  exit /b 1
)
echo.
echo Build complete: dist\ClassroomCloud.exe
pause
