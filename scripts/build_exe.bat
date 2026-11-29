@echo off
cd /d "%~dp0.."
python tools\build_exe.py --prepare-local-build
if errorlevel 1 exit /b 1
echo.
echo Done: dist\FnthinkBattery\FnthinkBattery.exe (keep the whole FnthinkBattery folder together)
pause
