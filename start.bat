@echo off
REM One-click launcher for Windows. First run creates a local Python environment (needs internet once),
REM then the app opens in your browser at http://127.0.0.1:8765 . Close this window to stop the app.
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (set PY=py -3) else (set PY=python)
if not exist .venv\Scripts\python.exe (
  echo First run: setting up Python environment, this takes a few minutes...
  %PY% -m venv .venv || (echo Python 3.11+ is required: https://www.python.org/downloads/ & pause & exit /b 1)
)
REM reinstall whenever pyproject.toml (dependencies) changed since the last install
fc /b pyproject.toml .venv\installed-pyproject.toml >nul 2>nul
if errorlevel 1 (
  .venv\Scripts\python.exe -m pip install --upgrade pip
  .venv\Scripts\python.exe -m pip install -e . || (pause & exit /b 1)
  copy /y pyproject.toml .venv\installed-pyproject.toml >nul
)
echo Starting CS2 Demo Analyzer at http://127.0.0.1:8765 ...
.venv\Scripts\python.exe -m cs2analyzer.cli serve
pause
