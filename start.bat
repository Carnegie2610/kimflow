@echo off
rem Windows: installs what KimFlow needs the first time, then starts it.
rem This is for running from the source code. The installer in packaging\ needs no Python.
setlocal
cd /d "%~dp0"
if exist .venv\Scripts\python.exe goto packages

set "PY="
for %%v in (3.13 3.12 3.11 3.10) do if not defined PY py -%%v -c "" >nul 2>&1 && set "PY=py -%%v"
if not defined PY python -c "import sys; sys.exit(not (3,10) <= sys.version_info[:2] <= (3,13))" >nul 2>&1 && set "PY=python"
if not defined PY (
  echo KimFlow needs Python 3.10 to 3.13. Please install it from python.org first.
  goto failed
)
echo First start: setting up KimFlow. This takes a few minutes.
%PY% -m venv .venv || goto failed

:packages
fc /b requirements.txt .venv\installed.txt >nul 2>&1 && goto run
.venv\Scripts\python -m pip install --quiet --upgrade pip
.venv\Scripts\python -m pip install --quiet -r requirements.txt || goto failed
copy /y requirements.txt .venv\installed.txt >nul

:run
start "" .venv\Scripts\pythonw.exe -X utf8 run.py
exit /b 0

:failed
echo.
echo KimFlow could not start. The lines above say why.
pause
exit /b 1
