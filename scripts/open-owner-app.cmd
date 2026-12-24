@echo off
rem Opens the owner's copy of Portfolio Tracker, run from source.
rem The dev Electron shell starts the Flask backend (py) and the Vite dev
rem server itself, so owner-only features such as SnapTrade (docs/snaptrade-personal.md)
rem and E*TRADE are available. Never use this for a customer build.
rem Works from the repo's scripts folder or from a copy anywhere else, such as the Desktop.
title Portfolio Tracker (owner copy)
set "APP_DIR=%~dp0.."
if not exist "%APP_DIR%\package.json" set "APP_DIR=C:\Users\Press\Portfolio_Tracking_client"
if not exist "%APP_DIR%\package.json" (
  echo Could not find the Portfolio Tracker source folder: %APP_DIR%
  goto :failed
)
cd /d "%APP_DIR%"
if not exist scripts\open-owner-app.cmd (
  echo This branch has no SnapTrade owner copy. Switch to a branch that has it, such as feat/snaptrade-personal.
)

if not exist node_modules\ (
  echo Installing JavaScript packages the first time...
  call npm install || goto :failed
)

py -c "import snaptrade_client" 2>nul || echo Note: the SnapTrade SDK is not installed. Run: py -m pip install snaptrade-python-sdk

call npm run electron || goto :failed
exit /b 0

:failed
echo.
echo Portfolio Tracker did not start. Read the messages above.
pause
exit /b 1
