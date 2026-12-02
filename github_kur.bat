@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo.
echo  GITHUB KURULUMU - botu GitHub'a yukler ve 7/24 calisir hale getirir
echo.
python kurulum.py github
echo.
pause
