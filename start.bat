@echo off
REM One-click launcher for Windows. The app opens in your browser at http://127.0.0.1:8765 . Close this window to stop it.
REM
REM Updating: unzip a new version anywhere (next to the old one is fine) and run its start.bat.
REM  - The Python environment is shared by every version, in %LOCALAPPDATA%\cs2-demo-analyzer\env.
REM  - Every start checks each required package against what is installed and installs only the missing or
REM    outdated ones. Nothing is reinstalled when nothing changed.
REM  - First start after an older version (which kept its own .venv): its packages are copied into the shared
REM    environment, so no download is needed.
REM  - Your settings, imported matches and parsed demos live in %USERPROFILE%\.cs2analyzer and are reused:
REM    demos are not parsed again; a new version only re-analyzes them in the background.
setlocal
cd /d "%~dp0"
set "ENVDIR=%LOCALAPPDATA%\cs2-demo-analyzer\env"
set "PYEXE=%ENVDIR%\Scripts\python.exe"
set "TODO=%TEMP%\cs2a-missing.txt"
where py >nul 2>nul
if %errorlevel%==0 (set "PY=py -3") else (set "PY=python")

if exist "%PYEXE%" (
  echo Found an existing installation: checking packages...
  goto check
)
echo First run of this version: setting up the shared Python environment...
%PY% -m venv "%ENVDIR%" || (echo Python 3.11+ is required: https://www.python.org/downloads/ & pause & exit /b 1)
"%PYEXE%" scripts\env_setup.py adopt

:check
REM an earlier 1.9.0 test build installed the app itself into the environment: remove that, the app runs from this folder
if exist "%ENVDIR%\installed-from.txt" (
  "%PYEXE%" -m pip uninstall -y -q cs2-demo-analyzer >nul 2>nul
  del "%ENVDIR%\installed-from.txt" "%ENVDIR%\installed-pyproject.toml" >nul 2>nul
)
"%PYEXE%" scripts\env_setup.py check > "%TODO%"
if %errorlevel%==0 goto run
if %errorlevel%==2 (echo Python 3.11+ is required: https://www.python.org/downloads/ & pause & exit /b 1)
echo Installing only what is missing or outdated:
type "%TODO%"
"%PYEXE%" -m pip install -r "%TODO%" || (pause & exit /b 1)

:run
echo Starting CS2 Demo Analyzer at http://127.0.0.1:8765 ...
"%PYEXE%" -m cs2analyzer.cli serve
pause
