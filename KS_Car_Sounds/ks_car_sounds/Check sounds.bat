@echo off
title KS Car Sounds check
cd /d "%~dp0"
where py >nul 2>&1 && (py -3 ks_car_sounds.py --check & goto :end)
python ks_car_sounds.py --check
:end
echo.
pause
