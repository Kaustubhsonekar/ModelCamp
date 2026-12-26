@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0..\Start-ModelCamp.ps1"
if errorlevel 1 (
    pause
    exit /b 1
)
start "" "http://localhost:8765/"
