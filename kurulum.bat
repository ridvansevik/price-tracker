@echo off
chcp 65001 >nul
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo Python bulunamadi. https://www.python.org/downloads/ adresinden kur ^(kurarken "Add Python to PATH" isaretle^).
  pause
  exit /b 1
)
echo Gerekli paketler kuruluyor...
python -m pip install -r requirements.txt
if not exist config.json (
  copy config.example.json config.json >nul
  echo config.json olusturuldu. Icindeki ntfy_konu ve urunler kismini kendine gore duzenle.
)
echo.
echo Kurulum tamam. Test bildirimi icin:  python tracker.py --test
echo Takibi baslatmak icin baslat.bat dosyasina cift tikla.
pause
