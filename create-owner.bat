@echo off
setlocal EnableExtensions
title DA.HEMA Intelligence - create your account
cd /d "%~dp0"

echo ============================================================
echo   Create your DA.HEMA Intelligence account
echo ============================================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo The local environment is missing.
    echo Double-click start.bat once first, then come back to this file.
    echo.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" scripts\create_owner.py
if errorlevel 2 (
    echo.
    echo The account was not created. Read the message above.
    echo.
    pause
    exit /b 1
)
if errorlevel 1 (
    echo.
    echo Nothing was changed.
    echo.
    pause
    exit /b 1
)

echo.
pause
exit /b 0
