@echo off
rem Opens the owner's copy of Portfolio Tracker, run from source.
rem The dev Electron shell starts the Flask backend (py) and the Vite dev
rem server itself, so owner-only features such as SnapTrade (docs/snaptrade-personal.md)
rem and E*TRADE are available. Never use this for a customer build.
title Portfolio Tracker (owner copy)
cd /d "%~dp0.."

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
