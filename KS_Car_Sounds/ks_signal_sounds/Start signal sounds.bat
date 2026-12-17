@echo off
title KS Car Sounds
cd /d "%~dp0"
where py >nul 2>&1 && (py -3 ks_signal_sounds.py & goto :end)
python ks_signal_sounds.py
:end
pause
