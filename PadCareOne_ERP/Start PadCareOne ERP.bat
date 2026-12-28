@echo off
setlocal EnableExtensions
title PadCareOne ERP
cd /d "%~dp0"

rem ---- locate a Python 3 interpreter -------------------------------------
set "PY="
if defined PADCARE_PYTHON if exist "%PADCARE_PYTHON%" set "PY=%PADCARE_PYTHON%"
if not defined PY (
  for %%P in ("%LOCALAPPDATA%\Programs\Python\Python312\python.exe" "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" "%LOCALAPPDATA%\Programs\Python\Python311\python.exe") do (
    if not defined PY if exist "%%~P" set "PY=%%~P"
  )
)
if not defined PY (
  where py >nul 2>nul
  if not errorlevel 1 set "PY=py -3"
)
if not defined PY (
  where python >nul 2>nul
  if not errorlevel 1 set "PY=python"
)
if not defined PY (
  echo.
  echo  Python 3.11 or newer was not found.
  echo  Install it from https://www.python.org/downloads/ and run this file again.
  echo.
  pause
  exit /b 1
)
%PY% -c "import sys" >nul 2>nul
if errorlevel 1 (
  echo.
  echo  The detected Python command does not work: %PY%
  echo  Set PADCARE_PYTHON to the full path of python.exe and run again.
  echo.
  pause
  exit /b 1
)

rem ---- install dependencies on first run ----------------------------------
%PY% -c "import fastapi, uvicorn, pydantic" >nul 2>nul
if errorlevel 1 (
  echo Installing Python dependencies from requirements.txt ...
  %PY% -m pip install -r requirements.txt
  if errorlevel 1 (
    echo.
    echo  Could not install the dependencies. Check your internet connection and try again.
    pause
    exit /b 1
  )
)

if not defined PADCARE_PORT set "PADCARE_PORT=8069"
echo.
echo  ============================================================
echo   PadCareOne ERP - Odoo-inspired onboarding and masters suite
echo  ============================================================
echo   URL      : http://127.0.0.1:%PADCARE_PORT%/
echo   Database : server\data\padcareone.db  - override with PADCARE_DB
echo   Logins   : admin / padcare@123  - also onboarding, legal, cs,
echo              finance and ceo, all with the same demo password
echo   Stop     : press Ctrl+C in this window
echo  ============================================================
echo.
start "" /min %PY% "%~dp0server\open_browser.py" %PADCARE_PORT%
%PY% -m server.main
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
  echo.
  echo Server exited with code %RC%.
  pause
)
endlocal
