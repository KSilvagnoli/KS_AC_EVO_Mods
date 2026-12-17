@echo off
title Remove KS Look Around
cd /d "%~dp0"
where py >nul 2>&1 && (py -3 install.py --remove & goto :end)
python install.py --remove
:end
echo.
pause
