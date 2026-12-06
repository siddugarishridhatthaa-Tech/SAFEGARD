@echo off
title GuardNexa-safety Emergency Platform
echo ============================================================
echo   Starting GuardNexa-safety Emergency Safety & Tracking Platform
echo ============================================================
echo.
cd /d "%~dp0"
echo Launching GuardNexa-safety web application...
start "" http://127.0.0.1:8000
python safegrid_standalone.py
pause
