@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
if not exist "Panorama-AI.cmd" (
  echo Tam Studio ZIP dosyasini yeni bir klasore cikartin.
  pause
  exit /b 1
)
call Panorama-AI.cmd --benchmark
exit /b %errorlevel%
