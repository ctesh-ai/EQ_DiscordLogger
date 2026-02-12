@echo off
REM ============================================================================
REM EQ PVP Discord Bot Launcher
REM ============================================================================
REM This script sets up and runs the EQ PVP Discord Bot on Windows.
REM ============================================================================

setlocal enabledelayedexpansion

echo ============================================================
echo EQ PVP Discord Bot Launcher
echo ============================================================
echo.

REM Get script directory
set "SCRIPT_DIR=%~dp0"
cd /d "%SCRIPT_DIR%"

REM Check for Python
echo Checking for Python...
python --version >nul 2>&1
if errorlevel 1 (
    echo.
    echo ERROR: Python not found!
    echo.
    echo Please install Python 3.10 or newer from:
    echo   https://www.python.org/downloads/
    echo.
    echo Make sure to check "Add Python to PATH" during installation.
    echo.
    pause
    exit /b 1
)

for /f "tokens=2 delims= " %%v in ('python --version') do set PYVER=%%v
echo Found Python %PYVER%

REM Check/create virtual environment
if not exist "venv\Scripts\activate.bat" (
    echo.
    echo Creating virtual environment...
    python -m venv venv
    if errorlevel 1 (
        echo ERROR: Failed to create virtual environment
        pause
        exit /b 1
    )
)

REM Activate virtual environment
echo Activating virtual environment...
call venv\Scripts\activate.bat

REM Install/update dependencies
echo.
echo Checking dependencies...
python -m pip install -q -r tools\requirements.txt
if errorlevel 1 (
    echo.
    echo ERROR: Failed to install dependencies
    echo Please check your internet connection and try again.
    pause
    exit /b 1
)

REM Check for config file
if not exist "config\config.yaml" (
    echo.
    echo ============================================================
    echo FIRST TIME SETUP REQUIRED
    echo ============================================================
    echo.
    echo Configuration file not found!
    echo.
    echo Please follow these steps:
    echo.
    echo 1. Copy config\config.template.yaml to config\config.yaml
    echo 2. Edit config\config.yaml and set:
    echo    - Your Discord bot token
    echo    - Your channel IDs
    echo    - Path to your EQ log file
    echo.
    echo See README.md for detailed setup instructions.
    echo.
    pause
    exit /b 1
)

REM Check for NPC timers database
if not exist "data\npc_timers.db" (
    echo.
    echo NPC timers database not found. Building it now...
    echo This may take a few minutes...
    echo.
    python tools\import_npc_timers.py --output data\npc_timers.db
    if errorlevel 1 (
        echo.
        echo ERROR: Failed to build NPC timers database
        echo Please check your internet connection and try again.
        pause
        exit /b 1
    )
    echo.
    echo NPC timers database created successfully!
    echo.
)

REM Run the bot
echo.
echo ============================================================
echo Starting EQ PVP Discord Bot...
echo ============================================================
echo.
echo Press Ctrl+C to stop the bot.
echo.

python -m eq_pvp_bot.main

echo.
echo Bot stopped.
pause
