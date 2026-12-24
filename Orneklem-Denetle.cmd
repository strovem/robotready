@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
for %%F in (backend\robotready\sample_audit.py backend\robotready\lake\sample_audit.py backend\robotready\lake\sample_plan.py backend\robotready\lake\street_audit.py web\dist\assets\atlas\streets\index.json) do (
  if not exist "%%F" (
    echo Eksik Studio dosyasi: %%F
    echo RobotReady-Studio ZIP dosyasinin tumunu yeni bir klasore cikartin.
    echo O klasordeki Orneklem-Denetle.cmd dosyasini acin.
    goto fail
  )
)
set "PY=%CD%\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=%USERPROFILE%\robotready\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Once README.md icindeki Python kurulumunu tamamlayin.
  goto fail
)
echo Tamamlanan arsivin klasorunu secin. Kontrol grubu ayrilarak konumsuz orneklem raporu uretilir.
cd backend || goto fail
"%PY%" -m robotready.sample_audit --choose-folder --filename-order lat-lon --streets --budget 100 --exclude-control
pause
if not errorlevel 1 exit /b 0
:fail
pause
exit /b 1
