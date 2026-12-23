@echo off
rem Double-click to run this step of 360 Drop Reframer. See INSTALL.md.
cd /d "%~dp0"
title Make Drops File
if not exist ".venv\Scripts\python.exe" (
  echo 360 Drop Reframer isn't installed yet. Double-click Install ^(Windows^) first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" launcher.py make
echo.
pause
