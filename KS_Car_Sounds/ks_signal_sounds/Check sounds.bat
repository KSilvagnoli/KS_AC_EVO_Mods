@echo off
title Check signal sounds
cd /d "%~dp0"
where py >nul 2>&1 && (py -3 ks_signal_sounds.py --check & goto :end)
python ks_signal_sounds.py --check
:end
echo.
pause
