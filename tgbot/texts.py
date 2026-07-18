"""Bot matnlari (xabarlar)."""
from __future__ import annotations

from .config import EFFECTS, SPEEDS, VOICES


def welcome(name: str) -> str:
    return (
        f"🎙 <b>Assalomu alaykum, {name}!</b>\n\n"
        "Men matnni tabiiy o'zbek ovoziga aylantiruvchi botman.\n\n"
        "Menga istalgan matnni yuboring — men uni ovozli xabar qilib qaytaraman.\n\n"
        "Pastdagi menyu orqali ovoz, tezlik va effektlarni sozlashingiz mumkin 👇"
    )


def help_text() -> str:
    return (
        "📖 <b>Yordam</b>\n\n"
        "Shunchaki matn yuboring va men uni ovozga aylantiraman.\n\n"
        "<b>Buyruqlar:</b>\n"
        "/start — Botni ishga tushirish\n"
        "/menu — Sozlamalar menyusi\n"
        "/settings — Joriy sozlamalar\n"
        "/help — Yordam\n\n"
        "<b>Imkoniyatlar:</b>\n"
        "🎤 2 xil ovoz (erkak/ayol)\n"
        "⚡ 4 xil tezlik\n"
        "🎵 17 xil audio effekt\n"
        "🎭 Ovoz klonlash (o'z ovozingiz)\n"
        "💰 Balans hisobi\n\n"
        "Maksimal matn uzunligi cheklangan, juda uzun matnni bo'lib yuboring."
    )


def settings_summary(prefs: dict[str, str]) -> str:
    voice = VOICES.get(prefs["voice"])
    speed = SPEEDS.get(prefs["speed"])
    effect = EFFECTS.get(prefs["effect"])
    if prefs.get("clone_mode"):
        voice_line = "🎤 Ovoz: <b>🎭 Mening ovozim (klon)</b>\n"
    else:
        voice_line = f"🎤 Ovoz: <b>{voice.emoji} {voice.label}</b>\n"
    return (
        "⚙️ <b>Joriy sozlamalaringiz:</b>\n\n"
        f"{voice_line}"
        f"⚡ Tezlik: <b>{speed.emoji} {speed.label}</b>\n"
        f"🎵 Effekt: <b>{effect.emoji} {effect.label}</b>"
    )


def menu_title() -> str:
    return "⚙️ <b>Sozlamalar</b>\n\nKerakli bo'limni tanlang:"


def choose_voice() -> str:
    return "🎤 <b>Ovozni tanlang:</b>"


def choose_speed() -> str:
    return "⚡ <b>Tezlikni tanlang:</b>"


def choose_effect() -> str:
    return "🎵 <b>Effektni tanlang:</b>"


def too_long(limit: int) -> str:
    return f"❌ Matn juda uzun. Maksimal {limit} belgi ruxsat etilgan."


def rate_limited() -> str:
    return "⏳ Birozdan so'ng urinib ko'ring, oldingi so'rovingiz hali tayyorlanmoqda."


def generating() -> str:
    return "⏳ Ovoz tayyorlanmoqda..."


def gen_error() -> str:
    return "❌ Kechirasiz, ovoz yaratishda xatolik yuz berdi. Qayta urinib ko'ring."


def empty_text() -> str:
    return "✍️ Iltimos, ovozga aylantirish uchun matn yuboring."


def _fmt_money(value: int) -> str:
    """Sonni mingliklarga ajratib ko'rsatadi: 1500000 -> '1 500 000'."""
    return f"{int(value):,}".replace(",", " ")


# Ommaviy alias (boshqa modullardan foydalanish uchun)
fmt_money = _fmt_money


def balance_text(balance: int, price: int) -> str:
    remaining = balance // price if price > 0 else 0
    return (
        "💰 <b>Sizning balansingiz</b>\n\n"
        f"Hozirgi balans: <b>{_fmt_money(balance)} so'm</b>\n"
        f"1 ta ovoz narxi: <b>{_fmt_money(price)} so'm</b>\n"
        f"Qolgan ovozlar: <b>{remaining} ta</b>\n\n"
        "Balansni to'ldirish uchun «➕ Balansni to'ldirish» tugmasini bosing."
    )


def topup_intro(card: str, holder: str, price: int, min_topup: int) -> str:
    if card:
        holder_line = f"👤 Karta egasi: <b>{holder}</b>\n" if holder else ""
        card_block = (
            f"💳 Karta raqami: <code>{card}</code>\n"
            f"{holder_line}\n"
            "💸 Quyidagi ilovalar orqali shu kartaga to'lashingiz mumkin:\n"
            "• Uzum Bank\n"
            "• Paynet\n"
            "• Click\n"
            "• Hamkorbank\n"
            "• Payme\n\n"
        )
    else:
        card_block = "⚠️ To'lov kartasi hali sozlanmagan. Administrator bilan bog'laning.\n\n"
    return (
        "➕ <b>Balansni to'ldirish</b>\n\n"
        f"1 ta ovoz narxi: <b>{_fmt_money(price)} so'm</b>\n\n"
        f"{card_block}"
        f"To'ldirish tartibi:\n"
        f"1️⃣ Yuqoridagi kartaga kerakli summani o'tkazing (eng kami {_fmt_money(min_topup)} so'm)\n"
        "2️⃣ To'lov chekining rasmini (skrinshot) shu yerga yuboring\n"
        "3️⃣ Administrator tasdiqlagach, balansingiz to'ldiriladi\n\n"
        "Chek rasmini yuboring 👇"
    )


def topup_ask_amount() -> str:
    return (
        "💵 To'ldirmoqchi bo'lgan summangizni yozing (faqat raqam, so'mda).\n\n"
        "Misol: <code>15000</code>"
    )


def topup_bad_amount(min_topup: int) -> str:
    return f"❌ Summa noto'g'ri. Eng kamida {_fmt_money(min_topup)} so'm kiriting."


def topup_need_receipt() -> str:
    return "📸 Iltimos, to'lov chekining <b>rasmini</b> yuboring."


def topup_submitted(amount: int) -> str:
    return (
        "✅ <b>So'rovingiz qabul qilindi!</b>\n\n"
        f"Summa: <b>{_fmt_money(amount)} so'm</b>\n\n"
        "Administrator tekshirgach, balansingizga qo'shiladi. "
        "Tasdiqlangach sizga xabar keladi."
    )


def topup_approved(amount: int, new_balance: int) -> str:
    return (
        "🎉 <b>Balansingiz to'ldirildi!</b>\n\n"
        f"Qo'shildi: <b>{_fmt_money(amount)} so'm</b>\n"
        f"Yangi balans: <b>{_fmt_money(new_balance)} so'm</b>"
    )


def topup_rejected(amount: int) -> str:
    return (
        "❌ <b>To'ldirish so'rovingiz rad etildi.</b>\n\n"
        f"Summa: <b>{_fmt_money(amount)} so'm</b>\n\n"
        "Agar bu xato deb hisoblasangiz, administrator bilan bog'laning."
    )


def insufficient_balance(balance: int, price: int) -> str:
    return (
        "⚠️ <b>Balans yetarli emas</b>\n\n"
        f"1 ta ovoz narxi: <b>{_fmt_money(price)} so'm</b>\n"
        f"Sizning balansingiz: <b>{_fmt_money(balance)} so'm</b>\n\n"
        "Davom etish uchun «➕ Balansni to'ldirish» orqali hisobingizni to'ldiring."
    )


# ──────────────────────────── Promokod ────────────────────────────

def promo_ask_code() -> str:
    return (
        "🎁 <b>Promokod</b>\n\n"
        "Promokodni kiriting (masalan: <code>BONUS2024</code>).\n\n"
        "Kod to'g'ri bo'lsa, balansingizga qo'shimcha mablag' qo'shiladi."
    )


def promo_redeemed(amount: int, new_balance: int) -> str:
    return (
        "🎉 <b>Promokod qabul qilindi!</b>\n\n"
        f"Qo'shildi: <b>{_fmt_money(amount)} so'm</b>\n"
        f"Yangi balans: <b>{_fmt_money(new_balance)} so'm</b>"
    )


def promo_error(status: str) -> str:
    mapping = {
        "not_found": "❌ Bunday promokod topilmadi. Kodни tekshirib qayta kiriting.",
        "inactive": "❌ Bu promokod faol emas.",
        "exhausted": "❌ Bu promokod limiti tugagan.",
        "already_used": "⚠️ Siz bu promokodni allaqachon ishlatgansiz.",
    }
    return mapping.get(status, "❌ Promokodни qo'llashda xatolik.")


# ──────────────────────────── Ovoz klonlash ────────────────────────────

def clone_intro(has_voice: bool) -> str:
    status = "✅ Sizda saqlangan ovoz namunasi bor." if has_voice else "ℹ️ Hali ovoz namunangiz yo'q."
    return (
        "🎭 <b>Ovoz klonlash</b>\n\n"
        f"{status}\n\n"
        "Bu funksiya <b>faqat sizning o'z ovozingiz</b> uchun mo'ljallangan. "
        "Boshqa odamning ovozini uning roziligisiz klonlash taqiqlanadi.\n\n"
        "Davom etish uchun pastdagi tugmani bosing."
    )


def clone_consent() -> str:
    return (
        "⚠️ <b>Muhim ogohlantirish</b>\n\n"
        "Davom etish orqali siz quyidagilarni tasdiqlaysiz:\n\n"
        "• Yuborayotgan ovoz <b>mening o'z ovozim</b>\n"
        "• Men boshqa shaxs ovozini ruxsatsiz klonlamayman\n"
        "• Klonlangan ovozdan firibgarlik yoki aldash uchun foydalanmayman\n\n"
        "Roziligingizni tasdiqlang 👇"
    )


def clone_ask_sample(min_seconds: int) -> str:
    return (
        "🎙 <b>Ovoz namunasini yuboring</b>\n\n"
        f"Iltimos, <b>{max(min_seconds, 10)}–30 soniya</b> aniq gapirilgan ovozli xabar "
        "(voice message) yoki audio fayl yuboring.\n\n"
        "💡 <b>Sifatli natija uchun maslahatlar:</b>\n"
        "• Tinch, aks-sadosiz xonada yozing\n"
        "• Mikrofon yoki telefonni og'zingizdan 10–20 sm uzoqda tuting\n"
        "• Tabiiy ohangda, ravon gapiring (shoshmang)\n"
        "• Fon shovqini, musiqa yoki boshqa ovozlar bo'lmasin\n"
        "• 20–30 soniyalik namuna eng yaxshi natija beradi"
    )


def clone_enrolling() -> str:
    return "⏳ Ovoz namunangiz tahlil qilinmoqda (tozalash + tembr tahlili)..."


def clone_enrolled(duration: float | None = None) -> str:
    dur_line = ""
    if duration:
        dur_line = f"🎚 Foydali audio: <b>{duration:.0f} soniya</b>\n"
    return (
        "✅ <b>Ovoz namunangiz saqlandi va tahlil qilindi!</b>\n\n"
        f"{dur_line}"
        "Endi menga matn yuboring — men uni <b>sizning ovozingizda</b> o'qib beraman.\n\n"
        "💡 <b>Sifatni yanada oshirish uchun</b> «➕ Yana namuna qo'shish» tugmasi orqali "
        "1–2 ta qo'shimcha namuna yuborishingiz mumkin."
    )


def clone_enabled() -> str:
    return "🎭 Klon rejimi <b>yoqildi</b>. Endi matnlar sizning ovozingizda o'qiladi."


def clone_disabled() -> str:
    return "🎭 Klon rejimi <b>o'chirildi</b>. Oddiy ovozlarga qaytdik."


def clone_no_voice() -> str:
    return (
        "❌ Sizda hali ovoz namunasi yo'q.\n\n"
        "Avval 🎭 menyusi orqali o'z ovozingizni yuboring."
    )


def clone_unavailable() -> str:
    return (
        "⚠️ Ovoz klonlash xizmati hozircha ishlamayapti.\n\n"
        "Iltimos, keyinroq urinib ko'ring."
    )


def clone_generating() -> str:
    return "⏳ Ovozingiz tayyorlanmoqda... (bu biroz vaqt olishi mumkin)"


def clone_bad_sample(min_seconds: int) -> str:
    return (
        f"❌ Namuna juda qisqa yoki sifatsiz. Kamida {min_seconds} soniya "
        "aniq gapirilgan ovozli xabar yuboring."
    )


def clone_deleted() -> str:
    return "🗑 Ovoz namunangiz o'chirildi."
