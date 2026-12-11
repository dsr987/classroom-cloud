@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\\Scripts\\python.exe" (
  echo Creating Python environment...
  py -3.11 -m venv .venv
  if errorlevel 1 (
    echo Python 3.11 was not found. Install Python 3.11 x64 and try again.
    pause
    exit /b 1
  )
)
".venv\\Scripts\\python.exe" -c "import fastapi, multipart, uvicorn" >nul 2>nul
if errorlevel 1 (
  echo Installing server dependencies...
  ".venv\\Scripts\\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 (
    echo Dependency installation failed.
    pause
    exit /b 1
  )
)
echo Starting Classroom Cloud on port 8765...
".venv\\Scripts\\python.exe" -m uvicorn server.main:app --host 0.0.0.0 --port 8765
pause
