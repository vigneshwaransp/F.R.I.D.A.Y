@echo off
cd /d "%~dp0"
if exist "%~dp0dist\FRIDAY\FRIDAY.exe" (
    start "" "%~dp0dist\FRIDAY\FRIDAY.exe"
) else (
    start "" /B "%~dp0backend\venv\Scripts\pythonw.exe" "%~dp0backend\desktop_app.py"
)
