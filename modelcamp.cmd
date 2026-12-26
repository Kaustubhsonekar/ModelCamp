@echo off
rem Portable launcher for the local ModelCamp engine.
setlocal EnableExtensions DisableDelayedExpansion
set "MODELCAMP_ROOT=%~dp0"
set "MODELCAMP_PS=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
set "MODELCAMP_START=%MODELCAMP_ROOT%Start-ModelCamp.ps1"
set "MODELCAMP_PUBLIC=%MODELCAMP_ROOT%Public-ModelCamp.ps1"
if not exist "%MODELCAMP_START%" (
  echo ModelCamp files are missing: "%MODELCAMP_ROOT%" 1>&2
  exit /b 2
)

if not "%~2"=="" goto invalid
if /I "%~1"=="help" goto help
if /I "%~1"=="--help" goto help
if /I "%~1"=="-h" goto help
if /I "%~1"=="status" goto status
if /I "%~1"=="public" goto public
if /I "%~1"=="share" goto public
if /I "%~1"=="unshare" goto public_stop
if /I "%~1"=="public-stop" goto public_stop
if /I "%~1"=="stop-public" goto public_stop
if /I "%~1"=="chat" goto chat
if /I "%~1"=="train" goto train
if /I "%~1"=="open" goto open
if /I "%~1"=="start" goto start
if not "%~1"=="" goto invalid

:open
call :start_server
if errorlevel 1 exit /b %errorlevel%
start "" "http://localhost:8765/"
exit /b 0

:chat
call :start_server
if errorlevel 1 exit /b %errorlevel%
start "" "http://localhost:8765/#playground"
exit /b 0

:train
call :start_server
if errorlevel 1 exit /b %errorlevel%
start "" "http://localhost:8765/#train"
exit /b 0

:start
call :start_server
exit /b %errorlevel%

:public
call "%MODELCAMP_PS%" -NoProfile -ExecutionPolicy Bypass -File "%MODELCAMP_PUBLIC%"
exit /b %errorlevel%

:public_stop
call "%MODELCAMP_PS%" -NoProfile -ExecutionPolicy Bypass -File "%MODELCAMP_PUBLIC%" -Stop
exit /b %errorlevel%

:status
call "%MODELCAMP_PS%" -NoProfile -ExecutionPolicy Bypass -Command ^
  "$u='http://127.0.0.1:8765/api/training'; try { $s=Invoke-RestMethod $u -TimeoutSec 2; Write-Output 'Local ModelCamp: running'; if($s.active){ Write-Output ('Active training: ' + $s.active) } else { Write-Output 'Active training: none' } } catch { Write-Output 'Local ModelCamp: stopped' }; $p=Join-Path $env:LOCALAPPDATA 'ModelCamp\public-url.txt'; $share=Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { $_.CommandLine -match 'share_modelcamp\.py' }; if($share -and (Test-Path $p)){ Write-Output ('Public link: ' + (Get-Content $p -Raw).Trim()) } else { Write-Output 'Public link: off' }"
exit /b %errorlevel%

:start_server
call "%MODELCAMP_PS%" -NoProfile -ExecutionPolicy Bypass -File "%MODELCAMP_START%"
exit /b %errorlevel%

:invalid
echo Run .\modelcamp.cmd help from the project folder for available commands. 1>&2
exit /b 2

:help
echo .\modelcamp.cmd              Start the local engine and open ModelCamp
echo .\modelcamp.cmd start        Start the local engine without a browser
echo .\modelcamp.cmd chat         Open the Playground
echo .\modelcamp.cmd train        Open Advanced Training
echo .\modelcamp.cmd status       Check the engine, training and sharing
echo .\modelcamp.cmd public       Create or show a public chat link
echo .\modelcamp.cmd public-stop  Turn off the public link
echo .\modelcamp.cmd help         List commands
exit /b 0
