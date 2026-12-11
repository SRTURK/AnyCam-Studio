@echo off
REM AnyCam launcher: pins the venv, the RAW decode cache (kept inside the workspace)
REM and the Adobe Camera Raw profile folder, then forwards every argument to the CLI.
REM Usage: anycam.cmd m240p --raw "X.dng" --dcp "Sony ILCE-7RM4 Adobe Standard.dcp" --wb auto --out out.jpg

setlocal
set "ANYCAM_ROOT=%~dp0"
if "%ANYCAM_ROOT:~-1%"=="\" set "ANYCAM_ROOT=%ANYCAM_ROOT:~0,-1%"

set "ANYCAM_CACHE_DIR=%ANYCAM_ROOT%\.cache\raw"
if not defined ANYCAM_ADOBE_DIR set "ANYCAM_ADOBE_DIR=C:\ProgramData\Adobe\CameraRaw\CameraProfiles\Adobe Standard"
set "PYTHONIOENCODING=utf-8"
set "PYTHONUTF8=1"

if not exist "%ANYCAM_CACHE_DIR%" mkdir "%ANYCAM_CACHE_DIR%" 2>nul
"%ANYCAM_ROOT%\.venv\Scripts\python.exe" "%ANYCAM_ROOT%\run_anycam.py" %*
