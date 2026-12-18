@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PY=%CD%\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=%USERPROFILE%\robotready\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Python ortami bulunamadi. README.md dosyasindaki Windows kurulumunu uygulayin.
  goto fail
)
set "OLD_MODEL=%USERPROFILE%\robotready\models\weights\segformer_b0_ade20k"
if not defined ROBOTREADY_MODEL_DIR if not exist "models\weights\segformer_b0_ade20k\model_quantized.onnx" if exist "%OLD_MODEL%\config.json" if exist "%OLD_MODEL%\model_quantized.onnx" set "ROBOTREADY_MODEL_DIR=%OLD_MODEL%"
if not defined ROBOTREADY_MODEL_DIR set "ROBOTREADY_MODEL_DIR=%CD%\models\weights\segformer_b0_ade20k"
if /i "%~1"=="check" goto check
if /i "%~1"=="install" goto install
if not exist "web\dist\assets\streets.js" (
  pushd web || goto fail
  call npm.cmd ci || goto fail
  call npm.cmd run build || goto fail
  popd
)
cd backend || goto fail
"%PY%" -m robotready.local
if errorlevel 1 goto fail
exit /b 0
:install
echo YOLOS-Tiny ve Depth Anything V2 Small - Apache-2.0
echo Hugging Face uzerinden eksik veya bozuk modeller indirilecek. Yaklasik 36 MB.
echo Hedef: "%ROBOTREADY_MODEL_DIR%"
choice /C EH /M "Devam edilsin mi"
if errorlevel 2 exit /b 0
if not errorlevel 1 exit /b 1
cd backend || goto fail
"%PY%" -m robotready.providers.vision.setup_model --detector || goto fail
"%PY%" -m robotready.providers.vision.setup_model --depth || goto fail
echo Kurulum tamamlandi. RobotReady sunucusunu yeniden baslatin.
goto probe
:check
cd backend || goto fail
:probe
echo Yapay test resmi ile yerel kontrol. Dogruluk olcumu yapilmaz.
"%PY%" -m robotready.providers.vision.check
set "RESULT=%ERRORLEVEL%"
echo ok = calisti, disabled = kapali, unavailable = kullanilamiyor, failed = hata
pause
exit /b %RESULT%
:fail
echo Baslatma durdu. Yukaridaki hata mesajini kontrol edin.
pause
exit /b 1
