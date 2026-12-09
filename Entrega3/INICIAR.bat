@echo off
chcp 65001 > nul
title SIMPA
rem Inicia o SIMPA novo (pasta SIMPA\django_backend), aplicando as migrações antes.
cd /d "%~dp0django_backend"
set "PY=python"
if exist "%~dp0..\.venv\Scripts\python.exe" set "PY=%~dp0..\.venv\Scripts\python.exe"
if exist "%~dp0.venv\Scripts\python.exe" set "PY=%~dp0.venv\Scripts\python.exe"
echo [1/2] Aplicando migrações do banco...
"%PY%" manage.py migrate
if errorlevel 1 (
    echo.
    echo Não foi possível aplicar as migrações. Verifique se o PostgreSQL está ligado e se o arquivo .env está correto.
    pause
    exit /b 1
)
echo.
echo [2/2] Iniciando em http://127.0.0.1:8000/  (Ctrl + C para encerrar)
start "" /min cmd /c "timeout /t 4 /nobreak >nul & start http://127.0.0.1:8000/"
"%PY%" manage.py runserver 127.0.0.1:8000
pause
