@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PYEXE="
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do if exist "%%D\python.exe" set "PYEXE=%%~fD\python.exe"
if defined PYEXE (
  "%PYEXE%" "%~dp0app.py" --stop
) else (
  where py >nul 2>nul
  if not errorlevel 1 (
    py -3 "%~dp0app.py" --stop
  ) else (
    python "%~dp0app.py" --stop
  )
)
timeout /t 2 >nul