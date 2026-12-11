@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" "%~dp0count_launch_steps.py" %*
) else (
    py -3 "%~dp0count_launch_steps.py" %*
)
set "RC=%ERRORLEVEL%"
echo.
pause
exit /b %RC%
