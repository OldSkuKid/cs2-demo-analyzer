@echo off
REM One-click launcher for Windows. The app opens in your browser at http://127.0.0.1:8765 . Close this window to stop it.
REM
REM Updating: unzip a new version anywhere (next to the old one is fine) and run its start.bat.
REM  - The Python environment is shared by every version, in %LOCALAPPDATA%\cs2-demo-analyzer\env, so it is only
REM    built once (first install, needs internet). A new version only installs what changed.
REM  - Your settings, imported matches and parsed demos live in %USERPROFILE%\.cs2analyzer and are reused:
REM    demos are not parsed again; a new version only re-analyzes them in the background.
setlocal
cd /d "%~dp0"
set "ENVDIR=%LOCALAPPDATA%\cs2-demo-analyzer\env"
set "PYEXE=%ENVDIR%\Scripts\python.exe"
where py >nul 2>nul
if %errorlevel%==0 (set "PY=py -3") else (set "PY=python")

if not exist "%PYEXE%" (
  echo First run: setting up the Python environment. This takes a few minutes and needs internet once...
  %PY% -m venv "%ENVDIR%" || (echo Python 3.11+ is required: https://www.python.org/downloads/ & pause & exit /b 1)
) else (
  echo Found an existing installation: reusing it.
)

REM dependencies changed (or first run): full install. Same dependencies, new folder: just point the app here (seconds).
fc /b pyproject.toml "%ENVDIR%\installed-pyproject.toml" >nul 2>nul
if errorlevel 1 goto full_install
> "%TEMP%\cs2a-here.txt" echo %CD%
fc "%TEMP%\cs2a-here.txt" "%ENVDIR%\installed-from.txt" >nul 2>nul
if errorlevel 1 goto link_here
goto run

:full_install
echo Installing / updating dependencies...
"%PYEXE%" -m pip install --upgrade pip -q
"%PYEXE%" -m pip install -e . || (pause & exit /b 1)
copy /y pyproject.toml "%ENVDIR%\installed-pyproject.toml" >nul
> "%ENVDIR%\installed-from.txt" echo %CD%
goto run

:link_here
echo Updating to this version (dependencies unchanged)...
"%PYEXE%" -m pip install --no-deps -e . -q || (pause & exit /b 1)
> "%ENVDIR%\installed-from.txt" echo %CD%

:run
echo Starting CS2 Demo Analyzer at http://127.0.0.1:8765 ...
"%PYEXE%" -m cs2analyzer.cli serve
pause
