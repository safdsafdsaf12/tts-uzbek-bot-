@echo off
REM O'zbek TTS botni ishga tushirish (Windows)
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [XATO] Virtual muhit topilmadi. Avval quyidagini bajaring:
    echo    python -m venv .venv
    echo    .venv\Scripts\pip install -r requirements.bot.txt
    pause
    exit /b 1
)

echo Bot ishga tushmoqda...
.venv\Scripts\python.exe -m tgbot
pause
