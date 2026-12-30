@echo off
setlocal
cd /d "%~dp0..\..\..\.."
if not exist ".cache\station03" mkdir ".cache\station03"
call "%ProgramFiles%\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat" >nul
if errorlevel 1 exit /b 1
cd .cache\station03
cl /nologo /EHsc /O2 /std:c++17 /LD /MT "..\..\modeling\PVInspection\Station03\Source\ambient03.cpp" /Fe:ambient03.dll
exit /b %errorlevel%
