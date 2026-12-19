@echo off
cd /d "%~dp0"
set "EP=1"
set "KIND=D"
set /p "EP=Episode number (press Enter for 1): "
set /p "KIND=D for draft preview, F for final (press Enter for draft): "
set "OPT=--draft"
if /i "%KIND%"=="F" set "OPT="
python tools\make_video.py %EP% %OPT%
if not errorlevel 1 start "" "episodes"
pause
