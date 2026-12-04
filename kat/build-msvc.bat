@echo off
rem MSVC build. Produces kat_compute.exe and kat_memory.exe.
setlocal
cd /d "%~dp0"
cl /nologo /O2 /std:c11 /W4 kat.c /Fe:kat_compute.exe
if errorlevel 1 exit /b 1
copy /y kat_compute.exe kat_memory.exe >nul
exit /b 0
