@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if not errorlevel 1 (
    py -3 -X utf8 agora.py --open
    exit /b
)
where python >nul 2>&1
if not errorlevel 1 (
    python -X utf8 agora.py --open
    exit /b
)
echo Python 3.10+ is required to run Agora from source.
pause
exit /b 1
