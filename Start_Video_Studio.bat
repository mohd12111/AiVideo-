@echo off
cd /d "%~dp0"
set URL=http://127.0.0.1:8765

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

python ovs.py studio
