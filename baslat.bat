@echo off
chcp 65001 >nul
title Fiyat Takibi
cd /d "%~dp0"
:dongu
python tracker.py
echo Takip durdu, 30 sn sonra yeniden baslatiliyor... (kapatmak icin pencereyi kapat)
timeout /t 30 >nul
goto dongu
