@echo off
REM AYAZ 3D komuta merkezi: sunucuyu başlatır ve varsayılan tarayıcıda açar (internetsiz çalışır).
cd /d "%~dp0"
start "" /b python -m app.web_sunucu
timeout /t 3 /nobreak >nul
start "" http://127.0.0.1:8600/
echo AYAZ calisiyor: http://127.0.0.1:8600/   (kapatmak icin bu pencereyi kapatin)
pause >nul
