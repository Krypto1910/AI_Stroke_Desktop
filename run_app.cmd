@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\run_app.ps1"
set "APP_EXIT=%ERRORLEVEL%"
if not "%APP_EXIT%"=="0" (
  echo.
  echo AI Stroke could not start. See %%LOCALAPPDATA%%\AI_Stroke\logs\launcher.log
  pause
)
exit /b %APP_EXIT%
