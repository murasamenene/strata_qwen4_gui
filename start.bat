@echo off
setlocal
cd /d "%~dp0"
set "PYW="

rem 1) Explicit override: STRATA_PYTHONW must point to a pythonw.exe with tkinter.
call :try_pythonw "%STRATA_PYTHONW%"
if defined PYW goto run

rem 2) Any pythonw.exe on PATH.
for /f "delims=" %%P in ('where pythonw 2^>nul') do (
  if not defined PYW call :try_pythonw "%%~P"
)
if defined PYW goto run

rem 3) Windows Python Launcher: ask py -3 where its pythonw.exe lives.
for /f "usebackq delims=" %%E in (`py -3 -c "import sys; print(sys.executable)" 2^>nul`) do (
  if not defined PYW call :try_pythonw "%%~dpEpythonw.exe"
)
if defined PYW goto run

echo.
echo pythonw.exe with tkinter was not found.
echo Install Python 3 with tkinter, or set STRATA_PYTHONW to a pythonw.exe that has it.
pause
exit /b 1

:run
start "" "%PYW%" "%~dp0strata_launcher.pyw"
exit /b 0

:try_pythonw
if defined PYW exit /b 0
if "%~1"=="" exit /b 0
if not exist "%~1" exit /b 0
"%~1" -c "import tkinter" >nul 2>nul
if not errorlevel 1 set "PYW=%~1"
exit /b 0
