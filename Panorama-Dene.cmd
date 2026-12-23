@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
for %%F in (backend\robotready\panorama_trial.py backend\robotready\lake\coverage.py backend\robotready\api\app.py web\dist\assets\inventory.js) do (
  if not exist "%%F" (
    echo Eksik Studio dosyasi: %%F
    echo RobotReady-Studio ZIP dosyasinin tumunu yeni bir klasore cikartin.
    echo O klasordeki Panorama-Dene.cmd dosyasini acin.
    goto fail
  )
)
set "PY=%CD%\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=%USERPROFILE%\robotready\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Once README.md icindeki Python kurulumunu tamamlayin.
  goto fail
)
echo Yerel onizleme - en fazla 5 panorama. AI kapali. Klasor ve izin pencerelerini takip edin.
cd backend || goto fail
"%PY%" -m robotready.panorama_trial
if not errorlevel 1 exit /b 0
:fail
pause
exit /b 1
