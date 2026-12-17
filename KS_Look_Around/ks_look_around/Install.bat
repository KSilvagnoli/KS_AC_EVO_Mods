@echo off
title Install KS Look Around
cd /d "%~dp0"
where py >nul 2>&1 && (py -3 install.py & goto :end)
python install.py
:end
echo.
pause
