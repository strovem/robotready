@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PY=%CD%\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=%USERPROFILE%\robotready\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Python ortami bulunamadi. README.md dosyasindaki Windows kurulumunu uygulayin.
  goto fail
)
if not exist "web\dist\index.html" (
  pushd web || goto fail
  call npm.cmd ci || goto fail
  call npm.cmd run build || goto fail
  popd
)
set "OLD_MODEL=%USERPROFILE%\robotready\models\weights\segformer_b0_ade20k"
if not defined ROBOTREADY_MODEL_DIR if not exist "models\weights\segformer_b0_ade20k\model_quantized.onnx" if exist "%OLD_MODEL%\config.json" if exist "%OLD_MODEL%\model_quantized.onnx" set "ROBOTREADY_MODEL_DIR=%OLD_MODEL%"
cd backend || goto fail
echo RobotReady - http://127.0.0.1:8765/ - Durdurmak icin Ctrl+C
"%PY%" -m uvicorn robotready.api.app:app --host 127.0.0.1 --port 8765
if errorlevel 1 goto fail
exit /b 0
:fail
echo Baslatma durdu. Yukaridaki hata mesajini kontrol edin.
pause
exit /b 1
