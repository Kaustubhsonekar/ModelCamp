@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0..\Public-ModelCamp.ps1"
if not errorlevel 1 if exist "%LOCALAPPDATA%\ModelCamp\mobile.png" start "" "%LOCALAPPDATA%\ModelCamp\mobile.png"
pause
