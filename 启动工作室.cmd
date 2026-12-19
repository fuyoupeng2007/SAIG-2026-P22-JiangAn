@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONDONTWRITEBYTECODE=1
if exist "D:\Python\python.exe" (
  "D:\Python\python.exe" studio\app.py --open
) else (
  python studio\app.py --open
)
if errorlevel 1 pause
