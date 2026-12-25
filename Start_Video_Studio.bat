@echo off
cd /d "%~dp0"
set URL=http://127.0.0.1:8765

:: Pick working Python (.venv first, else system Python)
set PY=python
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe

:: Only run first-time installer if FFmpeg OR core Python packages are actually missing
set NEED_INSTALL=0
where ffmpeg >nul 2>&1 || set NEED_INSTALL=1
"%PY%" -c "import cv2, numpy, PIL, scipy" >nul 2>&1 || set NEED_INSTALL=1

if "%NEED_INSTALL%"=="1" (
  echo.
  echo === First-time setup: installing missing free tools automatically ===
  powershell -ExecutionPolicy Bypass -File "%~dp0install\install.ps1"
  if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe
)

:: Start local backend first, then open app window after 1.5s so dropdowns load immediately!
start "Open Video Studio Backend" /min cmd /c ""%PY%" ovs.py studio"
timeout /t 2 /nobreak >nul

where msedge >nul 2>&1
if %ERRORLEVEL%==0 (
  start "" msedge --app=%URL%
) else (
  where chrome >nul 2>&1
  if %ERRORLEVEL%==0 (
    start "" chrome --app=%URL%
  ) else (
    start "" %URL%
  )
)
