@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" "%~dp0src\make_launch_zip.py" --ai %*
) else (
  py -3 "%~dp0src\make_launch_zip.py" --ai %*
)
if errorlevel 1 (
  echo AI source ZIP creation failed. See the error above.
  pause
  exit /b 1
)
echo AI source ZIP created successfully.
start "" "%~dp0app_zip"
