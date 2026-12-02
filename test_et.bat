@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem Windows uzun klasor yollarinda Python ortami bozulabildigi icin
rem ortami kisa bir yola kuruyoruz: %LOCALAPPDATA%\tahmin-botu-venv
set "UV_PROJECT_ENVIRONMENT=%LOCALAPPDATA%\tahmin-botu-venv"
echo.
echo  Tahmin botu deneme calismasi
echo  - Metaculus'a HICBIR tahmin gonderilmez (--dry-run)
echo  - Test alanindan en fazla 3 soru kullanilir (maliyet: yaklasik 1-2 dolar)
echo  - Raporlar "raporlar" klasorune kaydedilir
echo.
python -m uv run python main.py --mode test_questions --dry-run --max-questions 3
echo.
pause
