@echo off
cd /d "%~dp0"
where py >nul 2>nul && (py -3 app.py --check & pause & exit /b)
where python >nul 2>nul && (python app.py --check & pause & exit /b)
echo Python not found.
pause
