@echo off
title Her Eyes - ASCII Player
cd /d "%~dp0"

where pythonw >nul 2>&1
if not errorlevel 1 (
    if "%~1"=="" (
        start "" pythonw "%~dp0ascii_eyes.py"
    ) else (
        start "" pythonw "%~dp0ascii_eyes.py" "%~1"
    )
    exit /b 0
)

where python >nul 2>&1
if errorlevel 1 (
    echo Python was not found in PATH. Please install Python 3 and try again.
    pause
    exit /b 1
)

if "%~1"=="" (
    python "%~dp0ascii_eyes.py"
) else (
    python "%~dp0ascii_eyes.py" "%~1"
)

if errorlevel 1 (
    echo.
    echo Something went wrong. Press any key to close...
    pause >nul
)
