@echo off
chcp 65001 >nul
cls
cd /d C:\voice_agent

:: Проверяем, запущен ли сервер Ollama
tasklist /FI "IMAGENAME eq ollama.exe" 2>NUL | find /I /N "ollama.exe" >NUL
if "%ERRORLEVEL%"=="0" (
    echo Ollama уже запущена.
) else (
    echo Запускаю сервер Ollama...
    start "" ollama serve
    timeout /t 3 /nobreak >nul
)

call venv\Scripts\activate.bat
python agent.py
pause
