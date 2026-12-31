@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion

set "SRC_DIR=%~dp0"
if "%SRC_DIR:~-1%"=="\" set "SRC_DIR=%SRC_DIR:~0,-1%"
set "INSTALL_DIR=C:\voice_agent"

echo ========================================================
echo   УСТАНОВЩИК ГОЛОСОВОГО ИИ-АССИСТЕНТА (QWEN + SILERO)
echo ========================================================
echo.

if /I not "%SRC_DIR%"=="%INSTALL_DIR%" (
    if not exist "%INSTALL_DIR%" mkdir "%INSTALL_DIR%"
    copy /Y "%SRC_DIR%\agent.py" "%INSTALL_DIR%\" >nul
    if exist "%SRC_DIR%\settings_gui.py" copy /Y "%SRC_DIR%\settings_gui.py" "%INSTALL_DIR%\" >nul
    if exist "%SRC_DIR%\config.json" copy /Y "%SRC_DIR%\config.json" "%INSTALL_DIR%\" >nul
)

cd /d "%INSTALL_DIR%"

:: --------------------------------------------------------
:: ШАГ 1. Поиск реального Python 3.11 - 3.13
:: --------------------------------------------------------
echo [1/6] Ищу рабочий Python 3.11 - 3.13...
set "PY_CMD="

for %%P in (
    "%LocalAppData%\Programs\Python\Python312\python.exe"
    "%LocalAppData%\Programs\Python\Python311\python.exe"
    "%LocalAppData%\Programs\Python\Python313\python.exe"
    "C:\Python312\python.exe"
    "C:\Python311\python.exe"
    "C:\Program Files\Python312\python.exe"
    "C:\Program Files\Python311\python.exe"
) do (
    if exist %%P (
        %%P --version >nul 2>&1
        if !errorlevel! equ 0 (
            set "PY_CMD=%%P"
            echo       Найден рабочий Python: %%P
            goto :python_ready
        )
    )
)

echo       Подходящий Python не найден. Устанавливаю Python 3.12...
winget install -e --id Python.Python.3.12 --silent --accept-package-agreements --accept-source-agreements

set "LOCAL_PY=%LocalAppData%\Programs\Python\Python312\python.exe"
if exist "%LOCAL_PY%" (
    set "PY_CMD="%LOCAL_PY%""
) else (
    echo [ОШИБКА] Не удалось автоматически установить Python 3.12.
    pause
    exit /b 1
)

:python_ready
echo Использую Python: %PY_CMD%
echo.

:: --------------------------------------------------------
:: ШАГ 2. Создание venv и установка пакетов
:: --------------------------------------------------------
echo [2/6] Настраиваю виртуальное окружение...
if not exist "venv\Scripts\python.exe" (
    %PY_CMD% -m venv venv
)

call venv\Scripts\activate.bat

for /f "tokens=2 delims= " %%I in ('python --version 2^>^&1') do set "VENV_VER=%%I"
echo       Версия внутри venv: Python !VENV_VER!

python -m pip install --upgrade pip >nul 2>&1
echo       Проверяю и устанавливаю библиотеки Python...
pip install ollama faster-whisper sounddevice soundfile numpy torch pyautogui keyboard pygetwindow pyperclip pillow easyocr scipy omegaconf ddgs
if not "%errorlevel%"=="0" (
    echo [ОШИБКА] Ошибка установки библиотек Python.
    pause
    exit /b 1
)
echo.

:: --------------------------------------------------------
:: ШАГ 3. Установка и безопасный фоновый запуск Ollama
:: --------------------------------------------------------
echo [3/6] Проверяю Ollama...
set "OLLAMA_EXE="

if exist "%LocalAppData%\Programs\Ollama\ollama.exe" (
    set "OLLAMA_EXE=%LocalAppData%\Programs\Ollama\ollama.exe"
) else (
    for /f "delims=" %%I in ('where ollama 2^>nul') do set "OLLAMA_EXE=%%I"
)

if not defined OLLAMA_EXE (
    echo       Устанавливаю Ollama в тихом режиме...
    winget install -e --id Ollama.Ollama --silent --override "/VERYSILENT /NORESTART" --accept-package-agreements --accept-source-agreements
    ping -n 4 127.0.0.1 >nul
    if exist "%LocalAppData%\Programs\Ollama\ollama.exe" (
        set "OLLAMA_EXE=%LocalAppData%\Programs\Ollama\ollama.exe"
    )
)

if not defined OLLAMA_EXE (
    echo [ОШИБКА] Не удалось найти ollama.exe после установки.
    pause
    exit /b 1
)

echo       Использую Ollama: %OLLAMA_EXE%
echo       Проверяю и запускаю фоновый сервер Ollama...
powershell -NoProfile -Command "if (-not (Get-Process -Name 'ollama' -ErrorAction SilentlyContinue)) { Start-Process -FilePath '%OLLAMA_EXE%' -ArgumentList 'serve' -RedirectStandardOutput '%INSTALL_DIR%\ollama.log' -RedirectStandardError '%INSTALL_DIR%\ollama_err.log' -WindowStyle Hidden; Start-Sleep -Seconds 5 }"
echo.

:: --------------------------------------------------------
:: ШАГ 4. Проверка и загрузка модели qwen3:8b (без findstr!)
:: --------------------------------------------------------
echo [4/6] Проверяю и загружаю модель qwen3:8b (~5.2 ГБ, если её ещё нет)...
"%OLLAMA_EXE%" pull qwen3:8b
echo.

:: --------------------------------------------------------
:: ШАГ 5. Предзагрузка весов Whisper, Silero TTS и EasyOCR
:: --------------------------------------------------------
echo [5/6] Кэширую модели Whisper, Silero TTS и EasyOCR...
python -c "import torch, easyocr; from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8'); torch.hub.load('snakers4/silero-models', model='silero_tts', language='ru', speaker='v5_ru', trust_repo=True); easyocr.Reader(['ru', 'en'], gpu=False)"
if not "%errorlevel%"=="0" (
    echo       Пробую загрузку через зеркало Hugging Face...
    set "HF_ENDPOINT=https://hf-mirror.com"
    python -c "import torch, easyocr; from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8'); torch.hub.load('snakers4/silero-models', model='silero_tts', language='ru', speaker='v5_ru', trust_repo=True); easyocr.Reader(['ru', 'en'], gpu=False)"
)
echo.

:: --------------------------------------------------------
:: ШАГ 6. Создание батников запуска и ярлыков на Рабочем столе
:: --------------------------------------------------------
echo [6/6] Создаю файлы запуска и ярлыки...

(
echo @echo off
echo chcp 65001 ^>nul
echo cls
echo cd /d "%INSTALL_DIR%"
echo powershell -NoProfile -Command "if (-not (Get-Process -Name 'ollama' -ErrorAction SilentlyContinue)) { Start-Process -FilePath '%OLLAMA_EXE%' -ArgumentList 'serve' -RedirectStandardOutput '%INSTALL_DIR%\ollama.log' -RedirectStandardError '%INSTALL_DIR%\ollama_err.log' -WindowStyle Hidden; Start-Sleep -Seconds 4 }"
echo call venv\Scripts\activate.bat
echo python agent.py
echo pause
) > start_agent.bat

(
echo @echo off
echo cd /d "%INSTALL_DIR%"
echo start "" venv\Scripts\pythonw.exe settings_gui.py
) > settings.bat

powershell -NoProfile -Command "$ws = New-Object -ComObject WScript.Shell; $d = [Environment]::GetFolderPath('Desktop'); $s1 = $ws.CreateShortcut($d + '\Голосовой Ассистент.lnk'); $s1.TargetPath = '%INSTALL_DIR%\start_agent.bat'; $s1.WorkingDirectory = '%INSTALL_DIR%'; $s1.Save(); $s2 = $ws.CreateShortcut($d + '\Настройки Ассистента.lnk'); $s2.TargetPath = '%INSTALL_DIR%\settings.bat'; $s2.WorkingDirectory = '%INSTALL_DIR%'; $s2.Save()"

echo.
echo ========================================================
echo   УСТАНОВКА ПОЛНОСТЬЮ ЗАВЕРШЕНА!
echo   Ассистент установлен в: %INSTALL_DIR%
echo ========================================================
pause
