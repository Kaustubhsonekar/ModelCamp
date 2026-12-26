@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0..\Public-ModelCamp.ps1" -Stop
if errorlevel 1 pause
