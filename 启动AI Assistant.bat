@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PYW="
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do if exist "%%D\pythonw.exe" set "PYW=%%~fD\pythonw.exe"
if defined PYW (
  start "" "%PYW%" "%~dp0app.py"
) else (
  where pythonw >nul 2>nul
  if not errorlevel 1 (
    start "" pythonw "%~dp0app.py"
  ) else (
    echo 未找到 pythonw，尝试使用 pyw -3...
    start "" pyw -3 "%~dp0app.py"
  )
)
exit /b 0