@echo off
setlocal EnableDelayedExpansion
title NHL Lineup Bot

cd /d "%~dp0"

echo.
echo ========================================
echo   NHL Lineup Bot - Easy Launcher
echo ========================================
echo.

REM Find Python (try python, then py)
set PYTHON=
where python >nul 2>&1
if %ERRORLEVEL% equ 0 (
    for /f "delims=" %%i in ('python -c "import sys; print(sys.executable)" 2^>nul') do set PYTHON=%%i
)
if not defined PYTHON (
    where py >nul 2>&1
    if %ERRORLEVEL% equ 0 (
        for /f "delims=" %%i in ('py -3 -c "import sys; print(sys.executable)" 2^>nul') do set PYTHON=%%i
    )
)
if not defined PYTHON (
    echo ERROR: Python not found. Please install Python 3.10+ from https://www.python.org/downloads/
    echo During install, check "Add Python to PATH".
    echo.
    pause
    exit /b 1
)
echo Using Python: %PYTHON%
echo.

REM Create .env from .env.example if missing
if not exist ".env" (
    if exist ".env.example" (
        echo First-time setup: Creating .env from template...
        copy .env.example .env >nul
        echo.
        echo IMPORTANT: Open .env in Notepad and add your OpenAI API key.
        echo Get a key at https://platform.openai.com/api-keys
        echo.
        set /p OPEN_NOW="Open .env in Notepad now? (Y/n): "
        if /i not "!OPEN_NOW!"=="n" notepad .env
        echo.
        echo After saving your API key, run this launcher again.
        pause
        exit /b 0
    ) else (
        echo ERROR: .env.example not found. Cannot create .env.
        pause
        exit /b 1
    )
)

REM Create venv if missing
if not exist "venv\Scripts\activate.bat" (
    echo Creating virtual environment...
    "%PYTHON%" -m venv venv
    if %ERRORLEVEL% neq 0 (
        echo ERROR: Failed to create venv.
        pause
        exit /b 1
    )
    echo.
)

REM Activate venv and ensure deps
call venv\Scripts\activate.bat

REM Install/upgrade dependencies
echo Checking dependencies...
pip install -q -r requirements.txt
if %ERRORLEVEL% neq 0 (
    echo ERROR: Failed to install dependencies.
    pause
    exit /b 1
)

REM Install Playwright browser if needed
python -c "from playwright.sync_api import sync_playwright; sync_playwright().start().chromium.launch()" 2>nul
if %ERRORLEVEL% neq 0 (
    echo Installing Playwright browser (Chromium)...
    playwright install chromium
)
echo.

:menu
echo.
echo What would you like to do?
echo   1) Full run (scrape + get lineups) - enter a date
echo   2) Dry run (first-time X login test)
echo   3) LLM only (re-run AI on already scraped data)
echo   4) Show games for a date (no scrape/LLM)
echo   5) Exit
echo.
set /p CHOICE="Enter 1-5: "

if "%CHOICE%"=="1" goto full_run
if "%CHOICE%"=="2" goto dry_run
if "%CHOICE%"=="3" goto llm_only
if "%CHOICE%"=="4" goto games_only
if "%CHOICE%"=="5" goto end

echo Invalid choice. Try again.
goto menu

:full_run
echo.
set /p GAMEDATE="Enter date (YYYY-MM-DD) or press Enter for today: "
if "%GAMEDATE%"=="" for /f "delims=" %%d in ('powershell -NoProfile -Command "Get-Date -Format 'yyyy-MM-dd'" 2^>nul') do set GAMEDATE=%%d
echo.
echo Running full scrape + lineup extraction for %GAMEDATE%...
echo A Chrome window will open. Log in to X if prompted.
echo.
python -m src.cli %GAMEDATE%
echo.
pause
goto menu

:dry_run
echo.
set /p GAMEDATE="Enter date for dry run (YYYY-MM-DD) or press Enter for today: "
if "%GAMEDATE%"=="" for /f "delims=" %%d in ('powershell -NoProfile -Command "Get-Date -Format 'yyyy-MM-dd'" 2^>nul') do set GAMEDATE=%%d
echo.
echo Running dry run - Chrome will open. Log in to X if this is your first time.
echo.
python -m src.cli %GAMEDATE% --dry-run
echo.
pause
goto menu

:llm_only
echo.
set /p GAMEDATE="Enter date (YYYY-MM-DD): "
if "%GAMEDATE%"=="" (
    echo Date required.
    goto menu
)
echo.
echo Re-running LLM on scraped files...
python -m src.cli %GAMEDATE% --llm-only
echo.
pause
goto menu

:games_only
echo.
set /p GAMEDATE="Enter date (YYYY-MM-DD) or press Enter for today: "
if "%GAMEDATE%"=="" for /f "delims=" %%d in ('powershell -NoProfile -Command "Get-Date -Format 'yyyy-MM-dd'" 2^>nul') do set GAMEDATE=%%d
echo.
python -m src.cli %GAMEDATE% --games-only
echo.
pause
goto menu

:end
echo Goodbye!
exit /b 0
