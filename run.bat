@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Please run setup.bat first.
  if not defined AUDITOR_NO_PAUSE pause
  exit /b 1
)
".venv\Scripts\python.exe" "tools\launch.py" %*
set "CODE=%ERRORLEVEL%"
if not "%CODE%"=="0" if not defined AUDITOR_NO_PAUSE pause
exit /b %CODE%
