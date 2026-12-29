@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Uretim Hatti Yonetim Sistemi

set "PY=py -3"
%PY% --version >nul 2>&1 || set "PY=python"
%PY% --version >nul 2>&1 || (
  echo Python bulunamadi. https://www.python.org/downloads/ adresinden kurun.
  echo Kurulumda "Add python.exe to PATH" kutusunu isaretleyin.
  pause
  exit /b 1
)

%PY% -c "import streamlit, pandas" >nul 2>&1 || (
  echo Gerekli kutuphaneler yukleniyor...
  %PY% -m pip install -r requirements.txt || (echo Yukleme basarisiz. Internet baglantisini kontrol edin. & pause & exit /b 1)
)

echo.
echo Bu bilgisayardan:  http://localhost:8501
echo Telefondan asagidaki IP adresiyle :8501 ekleyerek baglanin:
ipconfig | findstr /c:"IPv4"
echo.
start "" /b cmd /c "timeout /t 5 >nul & start http://localhost:8501"
%PY% -m streamlit run app.py --server.address 0.0.0.0 --server.port 8501
pause
