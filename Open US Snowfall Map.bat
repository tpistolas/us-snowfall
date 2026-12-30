@echo off
setlocal
title US Snowfall Map
cd /d "%~dp0"

if not exist ".venv\Scripts\pythonw.exe" (
    echo Virtual environment not found at .venv\Scripts\pythonw.exe
    pause
    exit /b 1
)

if not exist "site\data\metadata.json" (
    echo Initial setup: downloading NOAA snowfall, resort status, and forecasts...
    echo.
    ".venv\Scripts\python.exe" build_data.py
    if errorlevel 1 (
        echo.
        echo Initial data build failed.
        pause
        exit /b %errorlevel%
    )
)

start "" ".venv\Scripts\pythonw.exe" run.py --launch
exit /b 0
