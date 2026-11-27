@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================
echo  Optik Kalite Mercimek Kontrol Sistemi
echo ============================================
echo.

:: Python komutunu bul
set PYTHON_CMD=
python --version >nul 2>&1
if %errorlevel% == 0 ( set PYTHON_CMD=python & goto check_streamlit )
py --version >nul 2>&1
if %errorlevel% == 0 ( set PYTHON_CMD=py & goto check_streamlit )

echo [HATA] Python bulunamadi!
echo Once "Kurulum.bat" dosyasini calistirin.
echo.
pause
exit /b 1

:check_streamlit
:: Streamlit kurulu mu kontrol et
%PYTHON_CMD% -c "import streamlit" >nul 2>&1
if %errorlevel% neq 0 (
    echo [!] Kutuphaneler eksik, otomatik kuruluyor...
    %PYTHON_CMD% -m pip install -r requirements.txt
    if %errorlevel% neq 0 (
        echo [HATA] Kurulum basarisiz. Lutfen internet baglantinizi kontrol edin.
        pause
        exit /b 1
    )
)

echo [OK] Sistem hazir.
echo.
echo Tarayici otomatik acilacak: http://localhost:8501
echo Kapatmak icin bu pencereyi kapatin.
echo.
%PYTHON_CMD% -m streamlit run app.py --browser.gatherUsageStats false
pause
