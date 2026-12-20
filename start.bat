@echo off
setlocal
cd /d "%~dp0"
title Mood Music System

echo Starting Mood Music System...

where py >nul 2>nul
if %errorlevel%==0 (
    py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3,9) else 1)" >nul 2>nul
    if %errorlevel%==0 (
        py -3 app.py
        goto :end
    )
)

where python >nul 2>nul
if %errorlevel%==0 (
    python -c "import sys; raise SystemExit(0 if sys.version_info >= (3,9) else 1)" >nul 2>nul
    if %errorlevel%==0 (
        python app.py
        goto :end
    )
)

where python3 >nul 2>nul
if %errorlevel%==0 (
    python3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3,9) else 1)" >nul 2>nul
    if %errorlevel%==0 (
        python3 app.py
        goto :end
    )
)

echo.
echo [ERROR] Python 3.9 or newer was not found.
echo Install a normal Python 3 runtime, then run this file again.
pause

:end
endlocal
