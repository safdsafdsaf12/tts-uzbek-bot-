# 🎙 O'zbek TTS Telegram Bot

Matnni tabiiy o'zbek ovoziga aylantiruvchi professional Telegram bot. Microsoft Edge Neural TTS asosida ishlaydi.

## ✨ Imkoniyatlar

- 🎤 **2 xil ovoz** — Erkak (Sardor) va Ayol (Madina)
- ⚡ **4 xil tezlik** — Sekin, Oddiy, Tez, Juda tez
- 🎵 **17 xil audio effekt** — Robot, Chipmunk, Yo'g'on, Dev, Aks-sado, G'or, Stadion, Bass, Telefon, Eski radio, Suv osti, Titroq, Vibrato, Mast, Kosmik, 8D, Xor
- 🎛 **Doimiy menyu + inline tugmalar** — qulay sozlamalar
- 🗄 **Ma'lumotlar bazasi** — SQLAlchemy async (SQLite yoki Postgres)
- 🛡 **Spam himoyasi** — rate limiting
- 📊 **Statistika** — foydalanish hisobi

## 📦 O'rnatish

### 1. Virtual muhit yaratish

```bash
python -m venv .venv
```

### 2. Paketlarni o'rnatish

```bash
# Windows
.venv\Scripts\pip install -r requirements.bot.txt

# Linux / macOS
.venv/bin/pip install -r requirements.bot.txt
```

### 3. Token kiritish

`.env` faylida `TELEGRAM_BOT_TOKEN` ni kiriting:

```
TELEGRAM_BOT_TOKEN=sizning_tokeningiz
```

Tokenni [@BotFather](https://t.me/BotFather) dan oling.

## 🚀 Ishga tushirish

### Oddiy usul (Tavsiya etiladi):

```bash
# Barcha xizmatlarni birga ishga tushirish
start_all.bat
```

### Yoki qo'lda:

```bash
# Terminal 1: XTTS ovoz klonlash xizmati
.venv-xtts\Scripts\python.exe start_xtts.py

# Terminal 2: Telegram bot
run_bot.bat
# yoki
.venv\Scripts\python.exe -m tgbot
```

> **Eslatma:** Ovoz klonlash funksiyasi ishlashi uchun **ikkala xizmat** birga ishga tushirilishi kerak.

## 🗂 Loyiha tuzilishi

```
tgbot/
├── __main__.py      # Kirish nuqtasi (python -m tgbot)
├── config.py        # Konfiguratsiya, ovozlar, tezliklar, effektlar
├── handlers.py      # Buyruqlar va callback handler'lari
├── keyboards.py     # Inline + doimiy reply tugmalar
├── audio.py         # TTS generatsiya + FFmpeg effektlari
├── middlewares.py   # Rate limiting
├── texts.py         # Bot matnlari
└── db/              # Ma'lumotlar bazasi qatlami
    ├── engine.py    # Ulanish va sessiya (SQLAlchemy async)
    ├── models.py    # Jadvallar: User, UsageLog
    ├── repo.py      # DB operatsiyalari
    └── migrate.py   # Eski JSON ma'lumotlarini ko'chirish
```

## 🗄 Ma'lumotlar bazasi

Bot foydalanuvchi sozlamalari va statistikani **SQLAlchemy (async)** orqali saqlaydi.

- **Standart:** lokal **SQLite** fayl (`data/bot.db`) — server o'rnatish shart emas
- **Postgres:** `.env` da `BOT_DATABASE_URL` ni ko'rsating, kod o'zgartirish kerak emas

```
# Postgres misol
BOT_DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/tts
```

> Botning birinchi ishga tushishida, agar eski `data/user_settings.json` mavjud bo'lsa, undagi sozlamalar va statistika avtomatik DB ga ko'chiriladi.

## 🎵 Effektlar haqida

Effektlar `imageio-ffmpeg` orqali ishlaydi — alohida FFmpeg o'rnatish shart emas, u paket bilan birga keladi.

## 📋 Buyruqlar

| Buyruq | Tavsif |
|--------|--------|
| `/start` | Botni ishga tushirish |
| `/menu` | Sozlamalar menyusi |
| `/settings` | Joriy sozlamalar |
| `/help` | Yordam |

---

> Eslatma: Bot to'g'ridan-to'g'ri Python orqali ishlaydi (`python -m tgbot`), Docker talab qilinmaydi. Ixtiyoriy ovoz klonlash uchun alohida `xtts_service` mikroservisi mavjud.
