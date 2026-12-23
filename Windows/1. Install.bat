@echo off
rem Double-click to install or update 360 Drop Reframer on Windows. See INSTALL.md.
cd /d "%~dp0.."
title Install 360 Drop Reframer
echo Installing 360 Drop Reframer
echo.
where py >nul 2>nul
if errorlevel 1 goto nopython
py -3 Program\install.py
echo.
pause
exit /b

:nopython
echo Python isn't installed yet. The Drop Finder needs it.
where winget >nul 2>nul
if errorlevel 1 goto website
choice /M "Install Python 3.13 now"
if errorlevel 2 goto website
winget install -e --id Python.Python.3.13 --accept-package-agreements --accept-source-agreements
echo.
echo When Python has finished installing, close this window and double-click 1. Install again.
pause
exit /b

:website
echo Opening python.org. Download and run the Python installer, then double-click 1. Install again.
start "" https://www.python.org/downloads/windows/
pause
