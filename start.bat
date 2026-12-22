@echo off
rem Windows: installs what KimFlow needs the first time, then starts it.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo First start: setting up KimFlow. This takes a few minutes.
  py -3 -m venv .venv || (echo Install Python 3.10 to 3.13 from python.org first. & pause & exit /b 1)
)
fc /b requirements.txt .venv\installed.txt >nul 2>&1 || (
  .venv\Scripts\python -m pip install --quiet --upgrade pip
  .venv\Scripts\python -m pip install --quiet -r requirements.txt || (pause & exit /b 1)
  copy /y requirements.txt .venv\installed.txt >nul
)
.venv\Scripts\python run.py
pause
