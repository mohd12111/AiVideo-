@echo off
cd /d "%~dp0"
set "URL=http://127.0.0.1:8765"
set "STAMP=%~dp0clients\.ovs_installed.ok"

set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"

:: Once installed (stamp file exists), NEVER check or reinstall again - open instantly!
if not exist "%STAMP%" (
  set "NEED_CORE=0"
  where ffmpeg >nul 2>&1 || set "NEED_CORE=1"
  "%PY%" -c "import cv2, numpy, PIL, scipy" >nul 2>&1 || set "NEED_CORE=1"
  if "%NEED_CORE%"=="1" (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install\install.ps1" -WithTranscribe -WithCutout -WithAudio
    if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
  )
  if not exist "%~dp0clients" mkdir "%~dp0clients" >nul 2>&1
  echo ok > "%STAMP%"
)

:: Start backend server SILENTLY in the background (zero black CMD popup window!)
powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 1 http://127.0.0.1:8765/api/meta | Out-Null; exit 0 } catch { exit 1 }" >nul 2>&1
if errorlevel 1 (
  powershell -NoProfile -Command "Start-Process -FilePath '%PY%' -ArgumentList 'ovs.py','studio','--no-auto-install' -WorkingDirectory '%~dp0' -WindowStyle Hidden"
  powershell -NoProfile -Command "for($i=0;$i -lt 30;$i++){ try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 1 http://127.0.0.1:8765/api/meta | Out-Null; exit 0 } catch { Start-Sleep -Milliseconds 350 } }" >nul 2>&1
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
