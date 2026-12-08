@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" "%~dp0scripts\repair_treasure_box_editor.py" %*
) else (
  py -3 "%~dp0scripts\repair_treasure_box_editor.py" %*
)
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" echo Repair failed. See the error above.
pause
exit /b %RC%
