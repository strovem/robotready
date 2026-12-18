@echo off
setlocal DisableDelayedExpansion
if not "%~1"=="" set "SOURCE_FOLDER=%~f1"
cd /d "%~dp0" || exit /b 1
set "PY=%CD%\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=%USERPROFILE%\robotready\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Once README.md icindeki Python kurulumunu tamamlayin.
  goto fail
)
if not exist "web\dist\assets\streets.js" (
  pushd web || goto fail
  call npm.cmd ci || goto fail
  call npm.cmd run build || goto fail
  popd
)
echo Enlem_boylam bicimli panoramalarin klasorunu secin. Her 120 saniyede tekrar taranir.
cd backend || goto fail
if "%~1"=="" (
  "%PY%" -m robotready.coverage --choose-folder --filename-order lat-lon --watch 120
) else (
  "%PY%" -m robotready.coverage --source "%SOURCE_FOLDER%\." --filename-order lat-lon --watch 120
)
if not errorlevel 1 exit /b 0
:fail
pause
exit /b 1
