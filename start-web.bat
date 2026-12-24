@echo off
setlocal EnableExtensions
title DA.HEMA Intelligence - website
cd /d "%~dp0"

echo ============================================================
echo   DA.HEMA Intelligence - website
echo ============================================================
echo.

where node >nul 2>&1
if errorlevel 1 (
    echo Node.js was not found.
    echo Install the LTS version from:  https://nodejs.org/en/download
    echo Then double-click this file again.
    echo.
    pause
    exit /b 1
)
echo [1/4] Node found:
node --version

if not exist "website" (
    echo The website folder is missing. Is this the project folder?
    pause
    exit /b 1
)
cd website

echo [2/4] Checking the API on 127.0.0.1:8000 ...
powershell -NoProfile -Command "try { $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 http://127.0.0.1:8000/health; exit 0 } catch { exit 1 }"
if errorlevel 1 (
    echo.
    echo The API is not running. Double-click start.bat first, leave that window open,
    echo then run this file again.
    echo.
    pause
    exit /b 1
)
echo       API is answering.

if not exist "node_modules" (
    echo [3/4] Installing the website packages. First time takes a few minutes ...
    call npm install
    if errorlevel 1 (
        echo.
        echo Installing the website packages failed. Check the internet connection.
        pause
        exit /b 1
    )
) else (
    echo [3/4] Website packages already installed.
)

echo [4/4] Starting the website.
echo.
echo     Open this in your browser:   http://127.0.0.1:3000
echo.
echo     Leave this window open. Ctrl+C stops it.
echo.
call npm run dev
if errorlevel 1 (
    echo.
    echo The website stopped with an error. Send me a photo of the lines above.
    pause
    exit /b 1
)
pause
exit /b 0
