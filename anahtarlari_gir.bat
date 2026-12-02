@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo.
echo  ANAHTAR GIRISI - acilan pencereye anahtarlarinizi yapistirin
echo.
python kurulum.py anahtarlar
echo.
pause
