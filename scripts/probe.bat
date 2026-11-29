@echo off
chcp 65001 >nul
cd /d "%~dp0.."
python fnthink_battery.pyw --probe
pause
