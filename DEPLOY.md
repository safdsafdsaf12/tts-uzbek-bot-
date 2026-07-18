# 🚀 O'zbek TTS Bot - Deploy Yo'riqnomasi

## ✅ Hozirgi Holat

Bot **muvaffaqiyatli deploy qilindi** va ishlayapti!

### Ishga Tushirilgan Xizmatlar:

1. ✅ **Telegram Bot** 
   - Username: `@uzbekai_tts_bot`
   - Status: **Ishlamoqda** ✅
   - Python: 3.13.2
   - Database: SQLite (d:\TTS uzbek bot\data\bot.db)

2. ✅ **XTTS Ovoz Klonlash Xizmati**
   - URL: `http://127.0.0.1:8100`
   - Status: **Ishlamoqda** ✅
   - Python: 3.11.9
   - Device: CPU
   - Model: XTTS-v2 (lazy-load, birinchi klonlashda yuklanadi)

---

## 🎯 Foydalanish

### Bot Buyruqlari:

- `/start` - Botni boshlash
- `/menu` - Sozlamalar menyusi
- `/settings` - Joriy sozlamalaringiz
- `/balance` - Balans va to'ldirish
- `/clone` - **Ovoz klonlash funksiyasi** 🎭
- `/help` - Yordam

### Ovoz Klonlash Qanday Ishlaydi:

1. Botga `/clone` buyrug'ini yuboring
2. Roziqlik (consent) tugmasini bosing ✅
3. **Kamida 5 soniyalik** ovoz namunasini yuboring (audio/voice message)
4. Ovoz namunasi qabul qilingandan keyin, klon rejimini yoqing
5. Endi matn yozganingizda **o'z ovozingizda** audio olasiz! 🎉

### Balans Tizimi:

- 1 ta TTS: **1500 so'm**
- Minimal to'ldirish: **1500 so'm**
- To'ldirish: Botdagi **💰 Balans** tugmasi orqali
- Chek yuboriladi → Admin tasdiqlaydi → Balans avtomatik to'ldiriladi

---

## 🔧 Xizmatlarni Boshqarish

### Avtomatik Ishga Tushirish (Tavsiya Etiladi):

```bat
start_all.bat
```

Bu skript **ikkala xizmatni** (bot + XTTS) bir vaqtda ishga tushiradi.

### Qo'lda Ishga Tushirish:

#### 1. XTTS xizmatini ishga tushirish:
```bat
REM Terminal 1
.venv-xtts\Scripts\python.exe start_xtts.py
```

#### 2. Botni ishga tushirish:
```bat
REM Terminal 2
.venv\Scripts\python.exe -m tgbot
```

Yoki:
```bat
run_bot.bat
```

### Xizmatlarni To'xtatish:

- **Ctrl+C** - terminal oynasida (yoki oynani yoping)
- Yoki PowerShell orqali:
```powershell
Get-Process python | Where-Object {$_.Path -like "*TTS uzbek bot*"} | Stop-Process
```

---

## 📊 Monitoring va Logs

### Bot Loglari:
Bot konsolda jonli log ko'rsatadi:
- Foydalanuvchi so'rovlari
- TTS generatsiyalari
- Balans operatsiyalari
- Xatolar va ogohlantirishlar

### XTTS Xizmati Loglari:
- Xizmat so'rovlari
- Model yuklash (birinchi marta)
- Enroll/clone operatsiyalari

### Database:
```
d:\TTS uzbek bot\data\bot.db
```
SQLite database - SQLite Browser bilan ochish mumkin.

---

## 🐛 Muammolarni Hal Qilish

### Bot ishlamayapti?

1. `.env` faylida `TELEGRAM_BOT_TOKEN` to'g'riligini tekshiring
2. Internet ulanishini tekshiring
3. Bot loglarini o'qing (xato xabarlari bo'lishi mumkin)

### Ovoz klonlash ishlamayapti?

1. XTTS xizmati ishlab turganini tekshiring:
   ```powershell
   # PowerShell
   curl.exe http://127.0.0.1:8100/health
   ```
   
2. Yoki test skriptini ishga tushiring:
   ```bat
   .venv\Scripts\python.exe test_xtts.py
   ```

3. Agar xizmat ishlamasa:
   ```bat
   .venv-xtts\Scripts\python.exe start_xtts.py
   ```

### Birinchi klonlash juda sekin?

Bu **NORMAL** 🔥 - XTTS-v2 modeli birinchi marta yuklanmoqda (~2-3 GB).
Keyingi klonlashlar tezroq bo'ladi (model xotirada saqlanadi).

### CPU da klonlash sekin?

Ha, bu normal. XTTS GPU uchun optimallashtirilgan.
- CPU: ~20-40 sekund
- GPU (CUDA): ~3-5 sekund

---

## 🔒 Xavfsizlik

### Admin Huquqlari:

Adminlar `.env` faylida belgilanadi:
```
ADMIN_IDS=5942303171
```

Admin paneli: `/admin`

### To'lov Ma'lumotlari:

```
PAYMENT_CARD=5614 6818 7320 4253
PAYMENT_CARD_HOLDER=ATOQUL JALILOV
```

**⚠️ Muhim:** Bu ma'lumotlarni hech kimga ko'rsatmang!

---

## 📈 Keyingi Qadamlar

### Production Deploy (Server):

1. **VPS/Dedicated Server** olish (Linux tavsiya etiladi)
2. **PostgreSQL** o'rnatish (SQLite o'rniga)
3. **Supervisor** yoki **systemd** orqali xizmatlarni avtomatlashtirish
4. **Nginx** reverse proxy qo'shish (agar API kerak bo'lsa)
5. **GPU server** (ovoz klonlashni tezlashtirish uchun)

### Backup:

```bat
REM Database backup
copy "data\bot.db" "backup\bot_%date%.db"

REM Voice samples backup  
xcopy "data\voices" "backup\voices" /E /I /Y
```

---

## 📞 Qo'llab-Quvvatlash

Muammolar yoki savollar bo'lsa:
1. `DEPLOY.md` (bu fayl) ni o'qing
2. Bot loglarini tekshiring
3. XTTS xizmati loglarini tekshiring
4. Test skriptlarini ishga tushiring

---

## 🎉 Xulosa

✅ **Bot to'liq ishga tushirildi va ishlayapti!**

**Telegram:** [@uzbekai_tts_bot](https://t.me/uzbekai_tts_bot)

**Asosiy Funksiyalar:**
- ✅ TTS (Edge-TTS, 2 ovoz, 4 tezlik, 17 effekt)
- ✅ Ovoz klonlash (XTTS-v2, professional sifat)
- ✅ Balans tizimi (chek + admin tasdiq)
- ✅ Admin panel (statistika, broadcast, ban, balans)
- ✅ Promokod tizimi
- ✅ Ban tizimi

**Tehnologiyalar:**
- aiogram 3.13 (Telegram bot)
- edge-tts 7.2.8 (Microsoft Neural TTS)
- coqui-tts 0.27.5 (XTTS-v2 ovoz klonlash)
- SQLAlchemy 2.0 (async database)
- FastAPI + uvicorn (XTTS xizmati)

**Barakalla! Botingiz tayyor.** 🚀
