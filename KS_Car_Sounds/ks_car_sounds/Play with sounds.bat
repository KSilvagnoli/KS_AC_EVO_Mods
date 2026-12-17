@echo off
cd /d "%~dp0"
where pyw >nul 2>&1 && (start "" pyw -3 with_game.py & exit /b)
start "" pythonw with_game.py
