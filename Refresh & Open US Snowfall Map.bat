@echo off
setlocal
title US Snowfall Map (Refreshing...)
cd /d "%~dp0"

if not exist ".venv\Scripts\pythonw.exe" (
    echo Virtual environment not found at .venv\Scripts\pythonw.exe
    pause
    exit /b 1
)

echo Refreshing live NOAA snowfall, resort status, and forecasts (~15 seconds)...
echo.
".venv\Scripts\python.exe" build_data.py
if errorlevel 1 (
    echo.
    echo Refresh failed.
    pause
    exit /b %errorlevel%
)

start "" ".venv\Scripts\pythonw.exe" run.py --launch
exit /b 0
