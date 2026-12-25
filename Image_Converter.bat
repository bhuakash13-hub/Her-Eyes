@echo off
title Universal Image Converter Dashboard
color 0B
cd /d "%~dp0"

where python >nul 2>&1
if errorlevel 1 (
    echo Python was not found in PATH. Please install Python 3 and try again.
    pause
    exit /b 1
)

python "%~dp0image_converter.py"
if errorlevel 1 (
    echo.
    echo Something went wrong. Press any key to close...
    pause >nul
)
