@echo off
chcp 65001 >nul
cd /d "%~dp0"

set "PORT=8003"
set "SCRIPT=s3.py"
set "LOG_FILE=%~dp0s3.log"

if not exist "%~dp0%SCRIPT%" (
    echo [ERR] Not found: %~dp0%SCRIPT%
    pause
    exit /b 1
)

netstat -ano | findstr /R /C:":%PORT% .*LISTENING" >nul
if %errorlevel%==0 (
    echo [INFO] Port %PORT% is already listening.
    exit /b 0
)

start "s3_8003" /b cmd /c "python -u "%~dp0%SCRIPT%" >> "%LOG_FILE%" 2>&1"
echo [OK] Started %SCRIPT% on port %PORT% (log: %LOG_FILE%)
