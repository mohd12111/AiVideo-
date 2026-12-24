@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  start "" http://127.0.0.1:8765
  ".venv\Scripts\python.exe" "studio\studio_app.py"
) else (
  start "" http://127.0.0.1:8765
  python "studio\studio_app.py"
)
