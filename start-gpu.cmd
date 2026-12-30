@echo off
setlocal
python -B "%~dp0start_gpu.py" %*
if errorlevel 1 pause
