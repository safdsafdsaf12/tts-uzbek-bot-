@echo off
REM Bot va XTTS xizmatlarini birga ishga tushirish
cd /d "%~dp0"

echo ============================================
echo O'zbek TTS Bot - To'liq Deploy
echo ============================================
echo.

REM 1. XTTS xizmatini tekshirish
if not exist ".venv-xtts\Scripts\python.exe" (
    echo [XATO] XTTS virtual muhiti topilmadi (.venv-xtts)
    pause
    exit /b 1
)

REM 2. Bot muhitini tekshirish
if not exist ".venv\Scripts\python.exe" (
    echo [XATO] Bot virtual muhiti topilmadi (.venv)
    pause
    exit /b 1
)

REM 3. .env faylini tekshirish
if not exist ".env" (
    echo [XATO] .env fayli topilmadi
    echo Iltimos .env.example dan nusxa oling va sozlang
    pause
    exit /b 1
)

echo [1/2] XTTS ovoz klonlash xizmatini ishga tushirish...
start "XTTS Service" /MIN cmd /c ".venv-xtts\Scripts\python.exe start_xtts.py"
timeout /t 5 /nobreak >nul

echo [2/2] Telegram botni ishga tushirish...
start "TTS Bot" cmd /k ".venv\Scripts\python.exe -m tgbot"

echo.
echo ============================================
echo Muvaffaqiyatli ishga tushdi!
echo ============================================
echo.
echo Bot: @uzbekai_tts_bot
echo XTTS xizmati: http://127.0.0.1:8100
echo.
echo Ikkala terminal oynasini yoping = xizmatlar to'xtaydi
echo.
pause
