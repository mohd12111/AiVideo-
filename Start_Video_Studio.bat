@echo off
cd /d "%~dp0"
set URL=http://127.0.0.1:8765

:: Auto-install all required tools ONCE if FFmpeg, .venv, or core packages are missing
set NEED_INSTALL=0
where ffmpeg >nul 2>&1 || set NEED_INSTALL=1
if not exist ".venv\Scripts\python.exe" set NEED_INSTALL=1
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import cv2, numpy, PIL, scipy" >nul 2>&1 || set NEED_INSTALL=1
)

if "%NEED_INSTALL%"=="1" (
  echo.
  echo === First-time setup: installing all required free tools automatically ===
  powershell -ExecutionPolicy Bypass -File "%~dp0install\install.ps1"
)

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

if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" ovs.py studio
) else (
  python ovs.py studio
)
