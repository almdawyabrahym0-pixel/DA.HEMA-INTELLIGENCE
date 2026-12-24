@echo off
setlocal EnableExtensions
title DA.HEMA Intelligence - reset your password
cd /d "%~dp0"

echo ============================================================
echo   Reset your DA.HEMA Intelligence password
echo ============================================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo The local environment is missing.
    echo Double-click start.bat once first, then come back to this file.
    echo.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" scripts\create_owner.py --reset-password
echo.
pause
exit /b 0
