@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
for %%F in (backend\robotready\city_verify.py backend\robotready\core\compare.py backend\robotready\providers\geo\topology.py backend\robotready\lake\reference_set.py) do (
  if not exist "%%F" (
    echo Eksik Studio dosyasi: %%F
    echo RobotReady-Studio ZIP dosyasinin tumunu yeni bir klasore cikartin.
    echo O klasordeki Sehir-Dogrula.cmd dosyasini acin.
    goto fail
  )
)
set "PY=%CD%\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=%USERPROFILE%\robotready\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Once README.md icindeki Python kurulumunu tamamlayin.
  goto fail
)
echo Paketlenmis tum sehir kesitleri tek tip 3 asamali dogrulama kapisindan geciriliyor.
cd backend || goto fail
"%PY%" -m robotready.city_verify --all-packs --strict
set "RC=%ERRORLEVEL%"
pause
if "%RC%"=="0" exit /b 0
exit /b %RC%
:fail
pause
exit /b 1
