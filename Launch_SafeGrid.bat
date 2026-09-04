@echo off
title SafeGrid Emergency Platform
echo ============================================================
echo   Starting SafeGrid Emergency Safety & Tracking Platform
echo ============================================================
echo.
cd /d "%~dp0"
echo Launching SafeGrid web application...
start "" http://127.0.0.1:8000
python safegrid_standalone.py
pause
