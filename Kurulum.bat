@echo off
chcp 65001 >nul
echo ============================================
echo  Optik Kalite Mercimek Kontrol Sistemi
echo  Kurulum Scripti
echo ============================================
echo.

:: Python var mi kontrol et
python --version >nul 2>&1
if %errorlevel% == 0 (
    echo [OK] Python bulundu.
    set PYTHON_CMD=python
    goto install
)

py --version >nul 2>&1
if %errorlevel% == 0 (
    echo [OK] Python bulundu.
    set PYTHON_CMD=py
    goto install
)

echo [HATA] Python bulunamadi!
echo.
echo Lutfen once Python yukleyin:
echo https://www.python.org/downloads/
echo.
echo Kurulumda "Add Python to PATH" secenegini isaretlemeyi unutmayin!
pause
exit /b 1

:install
echo.
echo Gerekli kutuphaneler yukleniyor...
echo (Bu islem 1-3 dakika surebilir, lutfen bekleyin)
echo.
%PYTHON_CMD% -m pip install --upgrade pip >nul 2>&1
%PYTHON_CMD% -m pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo.
    echo [HATA] Kurulum sirasinda bir sorun olustu.
    pause
    exit /b 1
)

echo.
echo ============================================
echo  Kurulum tamamlandi!
echo  Artik Baslat.bat ile programi acabilirsiniz.
echo ============================================
pause
