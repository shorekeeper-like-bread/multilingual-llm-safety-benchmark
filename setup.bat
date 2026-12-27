@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
cd /d "%~dp0"
set "CHECK=import sys; sys.exit(not (3,11) <= sys.version_info[:2] <= (3,13))"

py -3.12 -c "%CHECK%" >nul 2>&1 && set "PY=py -3.12" && goto found
py -3.13 -c "%CHECK%" >nul 2>&1 && set "PY=py -3.13" && goto found
py -3.11 -c "%CHECK%" >nul 2>&1 && set "PY=py -3.11" && goto found
python -c "%CHECK%" >nul 2>&1 && set "PY=python" && goto found

echo Python 3.11, 3.12 or 3.13 was not found.
echo Install it from https://www.python.org/downloads/ and run setup.bat again.
if not defined AUDITOR_NO_PAUSE pause
exit /b 1

:found
%PY% "tools\setup_env.py" %*
set "CODE=%ERRORLEVEL%"
if not defined AUDITOR_NO_PAUSE pause
exit /b %CODE%
