@echo off
rem Double-click to uninstall 360 Drop Reframer from Windows. See INSTALL.md.
rem Runs with the system Python, since it removes the tool's own Python (.venv).
cd /d "%~dp0.."
title Uninstall 360 Drop Reframer
echo Uninstalling 360 Drop Reframer
echo.
where py >nul 2>nul
if errorlevel 1 (
  echo Python isn't installed, so 360 Drop Reframer was never installed here.
  pause
  exit /b 1
)
py -3 Program\install.py --uninstall %*
echo.
pause
