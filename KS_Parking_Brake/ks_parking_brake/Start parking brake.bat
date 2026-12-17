@echo off
title KS Parking Brake
cd /d "%~dp0"
where py >nul 2>&1 && (py -3 ks_parking_brake.py & goto :end)
python ks_parking_brake.py
:end
pause
