@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

set "MODE=full"
set "CHECK_ONLY=0"
set "NO_LAUNCH=0"
set "LOG_DIR=%~dp0clients"
set "LOG_FILE=%LOG_DIR%\.ovs_setup.log"

for %%A in (%*) do (
  if /I "%%~A"=="--core-only" set "MODE=core"
  if /I "%%~A"=="--check"     set "CHECK_ONLY=1"
  if /I "%%~A"=="--no-launch" set "NO_LAUNCH=1"
)

if not exist "%LOG_DIR%" mkdir "%LOG_DIR%" >nul 2>&1
echo === Open Video Studio v5.6.0 Setup (%DATE% %TIME%) mode=%MODE% check=%CHECK_ONLY% === > "%LOG_FILE%"

echo.
echo ========================================================================
echo   Open Video Studio v5.6.0 - One-Click Setup (100%% Free ^& Local)
echo   Mode: %MODE%  ^|  Log: clients\.ovs_setup.log
echo ========================================================================
echo.

set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"

echo [1/7] Checking hardware, disk space, internet and installed tools...
where %PY% >nul 2>&1
if errorlevel 1 (
  echo   [MISS] Python not found yet - will install Python 3.12 via winget.
  set "NEED_PY=1"
) else (
  set "NEED_PY=0"
  "%PY%" "%~dp0install\setup_preflight.py"
  "%PY%" "%~dp0install\setup_preflight.py" >> "%LOG_FILE%" 2>&1
)
echo.

echo [2/7] Checking / installing core system tools (FFmpeg, Python, Node, HyperFrames)...
if "%CHECK_ONLY%"=="1" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install\install.ps1" -CheckOnly -WithTranscribe -WithCutout -WithAudio
) else (
  set "INST_ARGS="
  if "%MODE%"=="full" set "INST_ARGS=-WithTranscribe -WithCutout -WithAudio"
  set "NEED_CORE=0"
  where ffmpeg >nul 2>&1 || set "NEED_CORE=1"
  where node >nul 2>&1 || set "NEED_CORE=1"
  if "%NEED_PY%"=="1" set "NEED_CORE=1"
  if "!NEED_CORE!"=="1" (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install\install.ps1" !INST_ARGS! >> "%LOG_FILE%" 2>&1
    if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
    echo   [OK] Core system tools step completed.
  ) else (
    echo   [SKIP] FFmpeg, Python and Node.js are already installed.
  )
)
echo.

if "%CHECK_ONLY%"=="0" (
  for /f "usebackq delims=" %%P in (`powershell -NoProfile -Command "[System.Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [System.Environment]::GetEnvironmentVariable('Path','User')"`) do set "PATH=%%P"
)

echo [3/7] Checking / installing Python modules (%MODE%)...
if "%CHECK_ONLY%"=="1" (
  echo   [CHECK] Would verify requirements-core.txt and transcribe/cutout/audio in full mode.
) else (
  "%PY%" -c "import cv2, numpy, PIL, scipy" >nul 2>&1 || (
    echo   [INST] Installing requirements-core.txt...
    "%PY%" -m pip install -r "%~dp0requirements-core.txt" >> "%LOG_FILE%" 2>&1
  )
  if "%MODE%"=="full" (
    "%PY%" -c "import faster_whisper, rembg, librosa, soundfile, pysubs2" >nul 2>&1 || (
      echo   [INST] Installing Whisper, Rembg, Librosa and subtitle modules...
      "%PY%" -m pip install -r "%~dp0requirements-transcribe.txt" -r "%~dp0requirements-cutout.txt" -r "%~dp0requirements-audio.txt" >> "%LOG_FILE%" 2>&1
    )
  )
  echo   [OK] Python modules verified.
)
echo.

echo [4/7] Checking / downloading free local CC0 models (YuNet face + RNNoise)...
if "%CHECK_ONLY%"=="1" (
  echo   [CHECK] Would verify assets\models\face_detection_yunet_2023mar.onnx and sh.rnnn.
) else (
  set "NEED_MODELS=0"
  if not exist "assets\models\face_detection_yunet_2023mar.onnx" set "NEED_MODELS=1"
  if not exist "assets\models\sh.rnnn" set "NEED_MODELS=1"
  if "!NEED_MODELS!"=="0" (
    echo   [SKIP] CC0 models already present.
  ) else (
    "%PY%" "%~dp0src\core\download_assets.py" --minimal >> "%LOG_FILE%" 2>&1
    echo   [OK] CC0 models step completed.
  )
)
echo.

echo [5/7] Optional heavy tools (Blender 3D, Inkscape, ImageMagick, Kdenlive)...
if "%CHECK_ONLY%"=="1" (
  echo   [CHECK] Optional heavy tools skipped in check-only mode.
) else (
  choice /C YN /T 10 /D N /M "  Install optional heavy graphics/NLE tools now, ~5 GB? [N in 10s]"
  if errorlevel 2 (
    echo   [SKIP] Optional heavy tools skipped. Install later via install\install.ps1 -WithGraphics -WithNle
  ) else (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install\install.ps1" -WithGraphics -WithNle >> "%LOG_FILE%" 2>&1
    echo   [OK] Optional heavy tools step completed.
  )
)
echo.

echo [6/7] Creating Desktop shortcut ^& running System Doctor...
if "%CHECK_ONLY%"=="1" (
  echo   [CHECK] Would create Desktop icon "Open Video Studio" and run ovs.py doctor.
) else (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install\create_desktop_icon.ps1" >> "%LOG_FILE%" 2>&1
  "%PY%" "%~dp0ovs.py" doctor --no-write-profile >> "%LOG_FILE%" 2>&1
  echo   [OK] Desktop icon created and doctor check logged.
)
echo.

echo ok > "%LOG_DIR%\.ovs_installed.ok"
echo [7/7] Setup Summary:
"%PY%" "%~dp0install\setup_preflight.py" 2>nul
echo.
if "%CHECK_ONLY%"=="1" (
  echo === Check complete. Run Setup_Open_Video_Studio.bat without --check to install. ===
  exit /b 0
)
if "%NO_LAUNCH%"=="1" (
  echo === Setup complete! Launch anytime via "Open Video Studio" Desktop icon or Start_Video_Studio.bat ===
  exit /b 0
)
echo === Launching Open Video Studio ===
call "%~dp0Start_Video_Studio.bat"
exit /b 0
