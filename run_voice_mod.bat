@echo off
setlocal
chcp 65001 >nul

cd /d "%~dp0"

if not exist "voice_app\.venv\Scripts\activate.bat" (
    echo [ERRO] Ambiente virtual nao encontrado em voice_app\.venv.
    echo Execute primeiro o script install.ps1 no PowerShell.
    pause
    exit /b 1
)

call "voice_app\.venv\Scripts\activate.bat"
cd /d "%~dp0voice_app"

echo Iniciando Ready or Not Voice Mod (PT-BR)...
python -m src.main --menu %*

if errorlevel 1 (
    echo.
    echo [AVISO] O aplicativo encerrou com erro (codigo %errorlevel%).
    pause
)

endlocal
