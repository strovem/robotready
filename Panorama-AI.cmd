@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
if "%ROBOTREADY_PUBLIC_DEMO%"=="1" goto disabled
if defined ROBOTREADY_ALLOW_RESEARCH if not "%ROBOTREADY_ALLOW_RESEARCH%"=="1" goto disabled
for %%F in (backend\robotready\panorama_trial.py backend\robotready\lake\worker.py web\dist\assets\map.js) do (
  if not exist "%%F" (
    echo Tam RobotReady-Studio ZIP dosyasini yeni bir klasore cikartin.
    goto fail
  )
)
set "PY=%CD%\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=%USERPROFILE%\robotready\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Once README.md icindeki Windows Python kurulumunu tamamlayin.
  goto fail
)
set "TRIAL="
if /i "%~1"=="--benchmark" set "TRIAL=--benchmark"
if defined TRIAL (echo En fazla 100 panorama - Ctrl+C ile durdurabilirsiniz.) else (echo En fazla 5 panorama.)
echo SegFormer-B0 - CPU - Yalnizca ticari olmayan arastirma.
echo Lisans: https://huggingface.co/nvidia/segformer-b0-finetuned-ade-512-512
if not defined ROBOTREADY_MODEL_DIR if exist "models\weights\segformer_b0_ade20k\model_quantized.onnx" set "ROBOTREADY_MODEL_DIR=%CD%\models\weights\segformer_b0_ade20k"
if not defined ROBOTREADY_MODEL_DIR set "ROBOTREADY_MODEL_DIR=%USERPROFILE%\robotready\models\weights\segformer_b0_ade20k"
cd backend || goto fail
if exist "%ROBOTREADY_MODEL_DIR%\model_quantized.onnx" if exist "%ROBOTREADY_MODEL_DIR%\config.json" goto start
echo Yerel agirliklar eksik. Sadece model ve ayarlar Hugging Face uzerinden indirilir. Yaklasik 5 MB.
choice /C EH /M "Ticari olmayan arastirma lisansini kabul ediyor ve indirmeyi onayliyor musunuz"
if errorlevel 2 exit /b 0
if not errorlevel 1 exit /b 1
"%PY%" -m robotready.providers.vision.setup_model --weights-only || goto fail
:start
echo Klasor ve izin pencerelerini takip edin. Fotograflar yuklenmez.
"%PY%" -m robotready.panorama_trial --surface %TRIAL%
if not errorlevel 1 exit /b 0
goto fail
:disabled
echo Bu ortamda arastirma modeli kapali.
:fail
pause
exit /b 1
