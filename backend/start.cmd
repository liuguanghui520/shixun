@echo off
setlocal
python -B -X utf8 "%~dp0run.py" --lan %*
if errorlevel 1 pause
