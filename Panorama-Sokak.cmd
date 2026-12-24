@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
set "PY=%CD%\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=%USERPROFILE%\robotready\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo README.md icindeki Windows Python kurulumunu kontrol edin.
  pause
  exit /b 1
)
echo Kayitli 100'luk deneme - fotograf arsivi taranmaz. AI calismaz.
cd backend || exit /b 1
set "NOTES="
if /i "%~1"=="--notes" set "NOTES=--notes"
"%PY%" -m robotready.panorama_streets %NOTES%
if not errorlevel 1 exit /b 0
pause
exit /b 1
