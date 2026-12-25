@echo off
cd /d "%~dp0"
set URL=http://127.0.0.1:8765

:: Pick working Python (.venv first, else system Python)
set PY=python
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe

:: Auto-install ALL required tools & Python modules ONCE if any are missing
set NEED_CORE=0
where ffmpeg >nul 2>&1 || set NEED_CORE=1
"%PY%" -c "import cv2, numpy, PIL, scipy" >nul 2>&1 || set NEED_CORE=1
if "%NEED_CORE%"=="1" (
  echo === First-time setup: installing core free tools (FFmpeg, Python, Node, models) ===
  powershell -ExecutionPolicy Bypass -File "%~dp0install\install.ps1" -WithTranscribe -WithCutout -WithAudio
  if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe
) else (
  "%PY%" -c "import faster_whisper, rembg, librosa" >nul 2>&1 || (
    echo === Installing missing optional modules automatically (Whisper, Rembg, Librosa) ===
    "%PY%" -m pip install -r requirements-transcribe.txt -r requirements-cutout.txt -r requirements-audio.txt
  )
)

:: Check if server is already running; if not, auto-start it & wait until ready!
powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 1 http://127.0.0.1:8765/api/meta | Out-Null; exit 0 } catch { exit 1 }" >nul 2>&1
if errorlevel 1 (
  echo === Starting Open Video Studio Server on %URL% ===
  start "Open Video Studio Server" /min cmd /c ""%PY%" ovs.py studio"
  powershell -NoProfile -Command "for($i=0;$i -lt 30;$i++){ try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 1 http://127.0.0.1:8765/api/meta | Out-Null; exit 0 } catch { Start-Sleep -Milliseconds 500 } }; exit 0" >nul 2>&1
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
