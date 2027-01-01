@echo off
setlocal DisableDelayedExpansion
if not "%~1"=="" exit /b 2
if /i not "%~d0"=="D:" goto wrongpath
cd /d "%~dp0" || goto wrongpath
if not exist ".venv\Scripts\pythonw.exe" goto setup
if not exist ".venv\pyvenv.cfg" goto setup
if not exist "build\wash-c\7b8c009b30eb2be8\manifest.json" goto incomplete
if not exist "tools\wash_c\flow_f_manual.py" goto incomplete
set "TEMP=%~dp0"
set "TMP=%TEMP%"
set "TMPDIR=%TEMP%"
start "" "%~dp0.venv\Scripts\pythonw.exe" -I -B -X utf8 "%~dp0tools\wash_c\flow_f_manual.py"
if errorlevel 1 goto setup
exit /b 0

:setup
echo Set up the local Python 3.11+ .venv first. See Handoff\Start.md.
goto failed

:wrongpath
echo Get the entire project to a writable local folder on D:.
goto failed

:incomplete
echo The launcher or release is missing. Fetch the entire project with Git LFS first.

:failed
pause
exit /b 1
