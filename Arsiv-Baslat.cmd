@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
if not exist "backend\robotready\coverage.py" (
  echo Bu dosyayi Kapsama-Baslat.cmd ile ayni klasore koyun.
  goto fail
)
set "PY=%CD%\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=%USERPROFILE%\robotready\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Once README.md icindeki Python kurulumunu tamamlayin.
  goto fail
)
echo Tamamlanan arsivin klasorunu secin. Tek tarama yapilir. Fotograflar acilmaz.
cd backend || goto fail
"%PY%" -m robotready.coverage --choose-folder --filename-order lat-lon --watch 0
if not errorlevel 1 exit /b 0
:fail
pause
exit /b 1
