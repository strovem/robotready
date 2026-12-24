@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
for %%F in (backend\robotready\coverage.py backend\robotready\lake\coverage.py backend\robotready\lake\street_audit.py backend\robotready\lake\sample_plan.py backend\robotready\api\app.py web\dist\assets\atlas\streets\index.json web\dist\assets\inventory.js) do (
  if not exist "%%F" (
    echo Eksik Studio dosyasi: %%F
    echo RobotReady-Studio ZIP dosyasinin tumunu yeni bir klasore cikartin.
    echo O klasordeki Arsiv-Orneklem.cmd dosyasini acin.
    goto fail
  )
)
set "PY=%CD%\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=%USERPROFILE%\robotready\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Once README.md icindeki Python kurulumunu tamamlayin.
  goto fail
)
echo Tamamlanan arsivin klasorunu secin. Tek tarama ve orneklem plani yapilir. Fotograflar acilmaz.
cd backend || goto fail
"%PY%" -m robotready.coverage --choose-folder --filename-order lat-lon --watch 0 --streets --sample 1000
if not errorlevel 1 exit /b 0
:fail
pause
exit /b 1
