# 🎙 O'zbek TTS Telegram Bot — Loyiha hujjati

Matnni o'zbek ovoziga aylantiruvchi Telegram bot. Asosida Microsoft Edge Neural TTS,
qo'shimcha ravishda XTTS-v2 orqali **ovoz klonlash**, **balans/to'lov tizimi** va
**admin panel** mavjud.

> Bu hujjat loyihaning to'liq texnik tahlili. Foydalanuvchiga mo'ljallangan qisqacha
> README alohida (`README.md`) faylда.

---

## 1. Umumiy ko'rinish

Loyihada **uchta mustaqil qism** bor. Ular bir papkada yashaydi, lekin bir-biridan ajralgan:

| Qism | Papka | Holati | Vazifasi |
|------|-------|--------|----------|
| **Yengil bot** | `tgbot/` | ✅ Asosiy, faol ishlaydi | To'liq funksional Telegram bot (TTS, klon, balans, admin) |
| **XTTS mikroservis** | `xtts_service/` | ⚙️ Ixtiyoriy | Ovoz klonlash uchun alohida HTTP xizmat |
| **Eski stek** | `src/` | 🧪 Eksperimental/ishlatilmaydi | FastAPI API + RQ worker (mustaqil, faol emas) |

Kundalik ishlatiladigan va bu hujjatda asosiy e'tibor beriladigan qism — **`tgbot/`**.

### Nega ikkita Python muhiti?

- **`.venv`** (Python 3.13) — botning o'zi. `aiogram`, `edge-tts`, `SQLAlchemy` shu yerda.
- **`.venv-xtts`** (Python 3.11) — XTTS klonlash xizmati. `coqui-tts` Python 3.13 ni
  qo'llamagani uchun alohida muhit kerak. Bot bu xizmatga **HTTP orqali** murojaat qiladi.

---

## 2. Texnologiyalar

| Soha | Texnologiya |
|------|-------------|
| Bot freymvork | aiogram 3.13.1 (async) |
| TTS dvigatel | edge-tts 7.2.8 (Microsoft Neural ovozlari) |
| Audio effektlar | FFmpeg (`imageio-ffmpeg` orqali, alohida o'rnatish shart emas) |
| Ovoz klonlash | coqui-tts (XTTS-v2), torch/torchaudio, FastAPI + uvicorn |
| Ma'lumotlar bazasi | SQLAlchemy 2.0 async — standart SQLite, ixtiyoriy Postgres |
| Konfiguratsiya | `.env` + dotenv |

---

## 3. `tgbot/` — asosiy bot arxitekturasi

```
tgbot/
├── __main__.py      # Kirish nuqtasi: python -m tgbot
├── config.py        # Settings, ovozlar, tezliklar, effektlar, narx, adminlar
├── handlers.py      # Foydalanuvchi handlerlari (TTS, klon, balans, to'ldirish)
├── admin.py         # Admin panel (statistika, broadcast, ban, balans boshqaruvi)
├── keyboards.py     # Reply va inline tugmalar
├── texts.py         # Barcha bot matnlari (o'zbekcha)
├── middlewares.py   # BanMiddleware + ThrottlingMiddleware
├── xtts_client.py   # XTTS mikroservisiga HTTP klient
├── audio.py         # edge-tts generatsiya + FFmpeg effekt qatlami
└── db/
    ├── engine.py    # Async engine, sessiya, yengil migratsiyalar
    ├── models.py    # Jadvallar: User, UsageLog, TopUp
    ├── repo.py      # Barcha DB operatsiyalari
    └── migrate.py   # Eski JSON sozlamalarini DB ga ko'chirish
```

### Ishga tushish oqimi (`__main__.py`)

1. Token tekshiriladi (`.env` dan).
2. `init_db()` — jadvallar yaratiladi + yengil migratsiyalar qo'llanadi.
3. `migrate_json_if_needed()` — eski `user_settings.json` bo'lsa, DB ga ko'chiriladi.
4. `Dispatcher` `MemoryStorage` bilan (FSM holatlari uchun).
5. Middleware'lar ulanadi: `BanMiddleware` → `ThrottlingMiddleware`.
6. Router'lar: **`admin.router` birinchi**, keyin `handlers.router`.
7. Buyruqlar menyusi o'rnatiladi (adminlarga qo'shimcha `/admin`, `/clone`).
8. Polling boshlanadi.

---

## 4. Asosiy oqim: matn → ovoz

`handlers.handle_text` (faqat FSM holatisiz, buyruq bo'lmagan, menyu tugmasi bo'lmagan matnga):

1. Throttling tekshiruvi (spam himoyasi).
2. Matn bo'sh emasligi va `max_text_length` (3000) dan oshmasligi.
3. **Balansdan `tts_price` (1500 so'm) yechiladi** (`charge_for_tts`).
   Yetmasa — to'xtatiladi, "Balans yetarli emas" + to'ldirish tugmasi.
4. Klon rejimi yoqilganmi tekshiriladi (`get_clone_mode`):
   - **Ha** → XTTS xizmatiga `clone()` so'rovi (foydalanuvchi ovozida).
   - **Yo'q** → `audio.synthesize()` (edge-tts + tanlangan effekt).
5. Natija `answer_voice` bilan yuboriladi, `record_usage` yoziladi.
6. **Xato bo'lsa — yechilgan pul qaytariladi** (`adjust_balance(+price)`).
7. Vaqtinchalik fayl o'chiriladi.

> ⚠️ Minimal belgi cheklovi **yo'q** — bo'sh bo'lmagan istalgan matn (hatto 1 belgi) qabul qilinadi.

---

## 5. Funksiyalar (foydalanuvchi tomoni)

### 5.1 Sozlamalar
- 🎤 **Ovoz** — Erkak (Sardor) / Ayol (Madina) — `uz-UZ-*Neural`
- ⚡ **Tezlik** — Sekin / Oddiy / Tez / Juda tez (edge-tts `rate`)
- 🎵 **Effekt** — 17 ta FFmpeg effekti (robot, chipmunk, echo, bass, 8D va h.k.)

### 5.2 Balans
- 💰 Balans tugmasi / `/balance` — joriy balans, 1 ovoz narxi, qolgan ovozlar soni.
- ➕ **Balansni to'ldirish** oqimi (FSM):
  1. Summa kiritiladi (eng kami `min_topup`).
  2. Karta ma'lumotlari ko'rsatiladi (`.env` dan) → chek **rasmi** so'raladi.
  3. So'rov `TopUp` jadvaliga `pending` holatida yoziladi.
  4. Barcha adminlarga chek + ✅/❌ tugmalar yuboriladi.
  5. Admin tasdiqlasa — balans avtomatik to'ldiriladi, foydalanuvchiga xabar boradi.

### 5.3 Ovoz klonlash (🎭, `/clone`)
- XTTS xizmati ishlamasa — "hozircha ishlamayapti" deb chiqadi.
- Roziqlik (consent) so'raladi → ovoz namunasi (voice/audio, kamida 5 soniya) → `enroll`.
- Klon rejimini yoqish/o'chirish, namunani qayta yozish yoki o'chirish.
- Klon rejimi yoqilganda matnlar foydalanuvchi ovozida o'qiladi.

---

## 6. Admin panel (`admin.py`, `/admin`)

Faqat `.env` dagi `ADMIN_IDS` ro'yxatidagilarga ochiq (`AdminFilter` — `BaseFilter`).

| Bo'lim | Tavsif |
|--------|--------|
| 📊 Statistika | Jami/yangi/faol foydalanuvchilar, so'rovlar, belgilar, bloklanganlar, klon foydalanuvchilari |
| 📣 Broadcast | Barcha foydalanuvchilarga ommaviy xabar (tasdiqlash + Telegram limitlariga moslangan) |
| 🆕 Yangi userlar | So'nggi ro'yxatdan o'tganlar |
| 🏆 Top userlar | So'rovlar bo'yicha eng faollar |
| 🔍 User qidirish | ID **yoki** @username bo'yicha — to'liq karta + tezkor ban/unban |
| 💰 Balans | Qo'shish / Ayirish / O'rnatish / Top balanslar / To'ldirish so'rovlari |
| 🚫 Ban / ✅ Unban | ID yoki @username bo'yicha (adminni bloklab bo'lmaydi) |

**Xavfsizlik qatlamlari:**
- `AdminFilter` — admin router'ining barcha handlerlari faqat adminlarga.
- `BanMiddleware` — bloklangan foydalanuvchilar botdan foydalana olmaydi (adminlar mustasno).

---

## 7. Ma'lumotlar bazasi

Async SQLAlchemy. Standart — `data/bot.db` (SQLite). `BOT_DATABASE_URL` bilan Postgresga o'tadi.

### Jadvallar (`db/models.py`)

**User** — foydalanuvchi va sozlamalari:
`user_id`, `username`, `first_name`, `voice`, `speed`, `effect`,
`clone_mode`, `is_banned`, `balance`, `requests`, `chars`, `created_at`, `updated_at`.

**UsageLog** — har bir TTS so'rovi yozuvi (statistika uchun):
`id`, `user_id`, `chars`, `voice`, `speed`, `effect`, `created_at`.

**TopUp** — balansni to'ldirish so'rovlari:
`id`, `user_id`, `amount`, `status` (pending/approved/rejected),
`receipt_file_id`, `created_at`, `decided_at`.

### Yengil migratsiyalar (`db/engine.py`)
`init_db()` da `users` jadvaliga yetishmagan ustunlar `ALTER TABLE` bilan qo'shiladi:
`clone_mode`, `is_banned`, `balance`. Bu eski bazani buzmasdan yangilaydi.

---

## 8. Konfiguratsiya (`.env`)

```dotenv
# Telegram
TELEGRAM_BOT_TOKEN=...           # @BotFather dan
ADMIN_IDS=123456789,987654321    # vergul bilan; admin panelga kirish

# To'lov / balans
TTS_PRICE=1500                   # 1 ta ovoz narxi (so'm)
MIN_TOPUP=1500                   # minimal to'ldirish summasi
PAYMENT_CARD=8600...             # foydalanuvchilar pul o'tkazadigan karta
PAYMENT_CARD_HOLDER=Ism Familiya

# Ma'lumotlar bazasi (bo'sh = SQLite)
BOT_DATABASE_URL=

# XTTS klonlash xizmati
XTTS_URL=http://127.0.0.1:8100
XTTS_LANG=tr                     # XTTS o'zbekni rasman qo'llamaydi; tr eng yaqin
```

`config.py` dagi qattiq kodlangan qiymatlar: `max_text_length=3000`,
`rate_limit_seconds=2.0`, `xtts_timeout=180`, `voice_sample_min_seconds=5`,
standart sozlamalar (`female`, `normal`, `none`).

---

## 9. Ishga tushirish

### Bot (asosiy)
```bat
run_bot.bat
:: yoki
.venv\Scripts\python.exe -m tgbot
```

### XTTS klonlash xizmati (ixtiyoriy, alohida terminal)
```bat
.venv-xtts\Scripts\python.exe -m uvicorn xtts_service.app:app --host 127.0.0.1 --port 8100
```
Birinchi klonlashda XTTS-v2 modeli yuklab olinadi (bir necha GB) va CPU da sekin ishlaydi.

---

## 10. XTTS muhiti — o'rnatish va hal qilingan muammolar

`.venv-xtts` (Python 3.11) sozlash jarayonida hal qilingan muammolar:

1. **`torch` DLL xatosi** (`c10.dll` yuklanmadi) → `vcruntime140_1.dll` yetishmasdi.
   **Yechim:** Microsoft Visual C++ Redistributable (x64) o'rnatildi.
2. **`fastapi`/`uvicorn`/`python-multipart` yo'q edi** → o'rnatildi.
3. **`transformers` 5.9.0 mos kelmadi** (`isin_mps_friendly` import xatosi) →
   `transformers==4.57.1` ga tushirildi.
4. **`torchcodec` / FFmpeg shared DLL muammosi** — torch 2.11+ audio o'qishni
   `torchcodec` orqali qiladi, u esa FFmpeg shared kutubxonalarini (DLL) talab qiladi.
   **Yechim:** `app.py` da `torchaudio.load/save` ni `soundfile` ga yo'naltiruvchi
   shim qo'shildi — FFmpeg DLL umuman kerak emas. Bot tomoni audioni mono WAV ga
   `imageio-ffmpeg` (`ffmpeg.exe`) bilan aylantiradi.
5. **Coqui CPML litsenziya interaktiv so'rovi** → `COQUI_TOS_AGREED=1` bilan avtomatik.
6. **Uzun matn klonlashda xato** — `enable_text_splitting` `spacy` ni talab qilardi.
   **Yechim:** `spacy` o'rnatildi + spacy ishlamasa o'zimizning jumlalarga bo'lish
   fallback'i (`_split_text_simple` / `_infer_chunked`).

### Sifat yaxshilanishlari
- **Referens tozalash:** spektral shovqin kamaytirish (`noisereduce`), highpass filtr,
  sukunat kesish, RMS normalizatsiya.
- **Speaker latentlar** enroll paytida hisoblanib diskka keshlanadi (tez va barqaror).
- **Sozlangan inference:** `temperature`, `repetition_penalty`, `top_k/top_p` (env orqali).
- **To'g'ri chiqish formati:** klon/TTS audiosi Telegram voice uchun haqiqiy
  **OGG/Opus** ga kodlanadi (`audio.to_voice_ogg`) — bu shovqin/buzilishning oldini oladi.

**Holat:** ✅ Klonlash to'liq ishlaydi (14/14 test o'tgan). Ikkala xizmat alohida
jarayon sifatida ishga tushiriladi (bot + `xtts_service`).

---

## 11. `src/` — eski/eksperimental stek

`src/` da eskiroq, mustaqil arxitektura qoldiqlari bor (FastAPI API + RQ worker +
`tts_core`). Hozirgi faol `tgbot/` bilan **kod ulashmaydi** va undan mustaqil.

- **api** (FastAPI, `src/api/`) — `/tts`, `/tts/file` (txt/pdf), status, history, settings.
- **worker** (RQ, `src/worker/`) — navbatdagi TTS ishlarini bajaradi.
- **bot** (`src/bot/`) — bu stekning o'z boti.

Bu qism Postgres + Redis ni talab qilardi va `tts_core` modulidan foydalanadi
(`TTSJob`, `TTSFile`, `pydub`, `pypdf`). Faol rivojlantirilmayapti.

> **Eslatma:** Docker fayllari (`Dockerfile`, `docker-compose.yml`) olib tashlandi —
> ular faqat shu eski `src/` stekini ishga tushirardi. Faol bot Docker'siz,
> to'g'ridan-to'g'ri `python -m tgbot` orqali ishlaydi.

---

## 12. Holat xulosasi

| Funksiya | Holat |
|----------|-------|
| TTS (edge-tts, 2 ovoz, 4 tezlik, 17 effekt) | ✅ Ishlaydi |
| Balans + 1500 so'm/ovoz hisoblash | ✅ Ishlaydi (tekshirilgan) |
| Balansni to'ldirish (chek + admin tasdiq) | ✅ Ishlaydi |
| Admin panel (statistika, broadcast, ban, balans) | ✅ Ishlaydi |
| Promokod tizimi | ✅ Ishlaydi (tekshirilgan) |
| Ban tizimi (`BanMiddleware`) | ✅ Ishlaydi |
| Ovoz klonlash (enroll + clone + OGG/Opus) | ✅ Ishlaydi (14/14 test) |
| Eski `src/` stek | 🧪 Alohida/ishlatilmaydi |
