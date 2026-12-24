@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
echo Inceleme modu - yalnizca kaydettiginiz notlar yerel olarak saklanir.
call Panorama-Sokak.cmd --notes
exit /b %errorlevel%
