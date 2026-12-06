@echo off
title Stop GuardNexa-safety 24/7 Service
echo ============================================================
echo   Stopping GuardNexa-safety 24/7 Supervisor, Uvicorn, and Tunnel
echo ============================================================
echo.

taskkill /F /IM cloudflared.exe >nul 2>&1
taskkill /F /FI "WINDOWTITLE eq GuardNexa*" >nul 2>&1

:: Kill processes on port 8000
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :8000') do (
    taskkill /F /PID %%a >nul 2>&1
)

:: Find python run_247_service.py
wmic process where "commandline like '%%run_247_service.py%%'" call terminate >nul 2>&1

echo GuardNexa-safety 24/7 Service has been stopped successfully.
pause
