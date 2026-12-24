@echo off
setlocal EnableExtensions EnableDelayedExpansion
REM Uvicorn colour codes show as escape garbage in cmd, so they are turned off.
set "NO_COLOR=1"
set "PYTHONUNBUFFERED=1"
title DA.HEMA Intelligence - local start
cd /d "%~dp0"

echo ============================================================
echo   DA.HEMA Intelligence - local start
echo ============================================================
echo.

REM ---- 1. Python -------------------------------------------------
set "PY="
where py >nul 2>&1
if not errorlevel 1 (
    py -3 --version >nul 2>&1
    if not errorlevel 1 set "PY=py -3"
)
if not defined PY (
    where python >nul 2>&1
    if not errorlevel 1 (
        python --version >nul 2>&1
        if not errorlevel 1 set "PY=python"
    )
)
if not defined PY goto :no_python
echo [1/5] Python found:
%PY% --version
echo.

REM ---- 2. Virtual environment ------------------------------------
if not exist ".venv\Scripts\python.exe" (
    echo [2/5] Creating the local environment .venv ...
    %PY% -m venv .venv
    if errorlevel 1 goto :fail_venv
) else (
    echo [2/5] Local environment already there.
)
set "VPY=.venv\Scripts\python.exe"
if not exist "%VPY%" goto :fail_venv
echo.

REM ---- 3. Dependencies -------------------------------------------
set "NEED_INSTALL=0"
if not exist ".venv\requirements.snapshot" (
    set "NEED_INSTALL=1"
) else (
    fc /b requirements.txt ".venv\requirements.snapshot" >nul 2>&1
    if errorlevel 1 set "NEED_INSTALL=1"
)
if "!NEED_INSTALL!"=="1" (
    echo [3/5] Installing what the project needs. The first time takes a few minutes ...
    "%VPY%" -m pip install --upgrade pip
    "%VPY%" -m pip install -r requirements.txt
    if errorlevel 1 goto :fail_pip
    copy /y requirements.txt ".venv\requirements.snapshot" >nul
) else (
    echo [3/5] Everything is already installed.
)
echo.

REM ---- 4. Database -----------------------------------------------
echo [4/5] Preparing the database ...
"%VPY%" -m alembic upgrade head
if errorlevel 1 goto :fail_migrate
"%VPY%" scripts\seed_reference_data.py
if errorlevel 1 goto :fail_seed
echo.

REM ---- 5. Server -------------------------------------------------
echo [5/5] Starting the server.
echo.
echo     Open this in your browser:   http://127.0.0.1:8000
echo     API documentation:           http://127.0.0.1:8000/docs
echo.
echo     Leave this window open while you work. Ctrl+C stops it.
echo.
"%VPY%" -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --no-use-colors
if errorlevel 1 goto :fail_server
goto :end

:no_python
echo.
echo ------------------------------------------------------------
echo  Python was not found on this computer.
echo.
echo  1. Download it from:  https://www.python.org/downloads/windows/
echo  2. During setup, tick "Add python.exe to PATH".
echo  3. Double-click start.bat again.
echo ------------------------------------------------------------
echo.
pause
exit /b 1

:fail_venv
echo.
echo The local environment could not be created.
echo Check that the folder is writable and that Python installed correctly.
echo.
pause
exit /b 1

:fail_pip
echo.
echo Installing the dependencies failed.
echo The most common cause is no internet connection.
echo Try again; if it keeps failing, send me a photo of the lines above.
echo.
pause
exit /b 1

:fail_migrate
echo.
echo Preparing the database failed.
echo Send me a photo of the lines above this one.
echo.
pause
exit /b 1

:fail_seed
echo.
echo Loading the roles and permissions failed.
echo Send me a photo of the lines above this one.
echo.
pause
exit /b 1

:fail_server
echo.
echo The server stopped with an error.
echo If the message mentions a port already in use, another copy is probably
echo still running: close the other window and try again.
echo.
pause
exit /b 1

:end
echo.
echo Server stopped.
pause
exit /b 0
