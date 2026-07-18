"""Bot handler'lari (buyruqlar, callback'lar, matn ishlovchisi)."""
from __future__ import annotations

import logging
import uuid
from pathlib import Path

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import BufferedInputFile, CallbackQuery, Message

from . import audio, keyboards, texts
from .config import EFFECTS, SPEEDS, VOICES, settings
from .db import repo
from . import xtts_client

logger = logging.getLogger(__name__)
router = Router()

# Bir vaqtda bitta foydalanuvchi uchun faqat bitta TTS/klon ishlovi (parallel spam himoyasi).
# Klon CPU da 20-40s olishi mumkin, shu sababli throttling yetarli emas.
_processing_users: set[int] = set()


class TopUpStates(StatesGroup):
    """Balansni to'ldirish jarayoni holatlari."""
    amount = State()    # to'ldirish summasini kutish
    receipt = State()   # to'lov chekining rasmini kutish


class CloneStates(StatesGroup):
    """Ovoz klonlash jarayoni holatlari."""
    sample = State()        # birinchi ovoz namunasini kutish (yangi ovoz)
    append_sample = State() # qo'shimcha namunani kutish (sifatni oshirish)


class PromoStates(StatesGroup):
    """Promokod kiritish holati."""
    code = State()


def _profile(message: Message) -> tuple[int, str | None, str | None]:
    """Xabardan user_id, username, first_name ni ajratib oladi."""
    u = message.from_user
    return u.id, u.username, u.first_name


# ──────────────────────────── Buyruqlar ────────────────────────────

@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    user_id, username, first_name = _profile(message)
    await repo.get_or_create_user(user_id, username, first_name)
    await message.answer(
        texts.welcome(first_name or "do'stim"),
        reply_markup=keyboards.reply_menu(),
    )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(texts.help_text(), reply_markup=keyboards.reply_menu())


@router.message(Command("menu"))
async def cmd_menu(message: Message) -> None:
    await message.answer(texts.menu_title(), reply_markup=keyboards.reply_menu())


@router.message(Command("settings"))
async def cmd_settings(message: Message) -> None:
    prefs = await repo.get_or_create_user(message.from_user.id)
    await message.answer(texts.settings_summary(prefs), reply_markup=keyboards.main_menu())


@router.message(Command("balance"))
async def cmd_balance(message: Message) -> None:
    await repo.get_or_create_user(message.from_user.id)
    balance = await repo.get_balance(message.from_user.id)
    await message.answer(
        texts.balance_text(balance, settings.tts_price),
        reply_markup=keyboards.balance_menu(),
    )


@router.message(Command("promo"))
async def cmd_promo(message: Message, state: FSMContext) -> None:
    await repo.get_or_create_user(message.from_user.id)
    await state.set_state(PromoStates.code)
    await message.answer(texts.promo_ask_code(), reply_markup=keyboards.promo_cancel_menu())


@router.message(Command("clone"))
async def cmd_clone(message: Message) -> None:
    await repo.get_or_create_user(message.from_user.id)
    await _show_clone_menu(message, message.from_user.id)


# ──────────────────────────── Doimiy menyu tugmalari ────────────────────────────

@router.message(F.text == keyboards.BTN_VOICE)
async def btn_voice(message: Message) -> None:
    prefs = await repo.get_or_create_user(message.from_user.id)
    kb = await _voice_menu_kb(message.from_user.id, prefs["voice"])
    await message.answer(texts.choose_voice(), reply_markup=kb)


@router.message(F.text == keyboards.BTN_SPEED)
async def btn_speed(message: Message) -> None:
    prefs = await repo.get_or_create_user(message.from_user.id)
    await message.answer(texts.choose_speed(), reply_markup=keyboards.speed_menu(prefs["speed"]))


@router.message(F.text == keyboards.BTN_EFFECT)
async def btn_effect(message: Message) -> None:
    prefs = await repo.get_or_create_user(message.from_user.id)
    await message.answer(texts.choose_effect(), reply_markup=keyboards.effect_menu(prefs["effect"]))


@router.message(F.text == keyboards.BTN_SETTINGS)
async def btn_settings(message: Message) -> None:
    prefs = await repo.get_or_create_user(message.from_user.id)
    await message.answer(texts.settings_summary(prefs))


@router.message(F.text == keyboards.BTN_BALANCE)
async def btn_balance(message: Message) -> None:
    await repo.get_or_create_user(message.from_user.id)
    balance = await repo.get_balance(message.from_user.id)
    await message.answer(
        texts.balance_text(balance, settings.tts_price),
        reply_markup=keyboards.balance_menu(),
    )


@router.message(F.text == keyboards.BTN_PROMO)
async def btn_promo(message: Message, state: FSMContext) -> None:
    await repo.get_or_create_user(message.from_user.id)
    await state.set_state(PromoStates.code)
    await message.answer(texts.promo_ask_code(), reply_markup=keyboards.promo_cancel_menu())


@router.message(F.text == keyboards.BTN_CLONE)
async def btn_clone(message: Message) -> None:
    await repo.get_or_create_user(message.from_user.id)
    await _show_clone_menu(message, message.from_user.id)


async def _show_clone_menu(message: Message, user_id: int) -> None:
    """Klonlash bo'limini ko'rsatadi (xizmat holatini hisobga olib)."""
    if not await xtts_client.is_available():
        await message.answer(texts.clone_unavailable())
        return
    try:
        has_voice = await xtts_client.has_voice(user_id)
    except xtts_client.XTTSUnavailable:
        await message.answer(texts.clone_unavailable())
        return
    clone_on = await repo.get_clone_mode(user_id)
    await message.answer(
        texts.clone_intro(has_voice),
        reply_markup=keyboards.clone_intro_menu(has_voice, clone_on),
    )


async def _voice_menu_kb(user_id: int, current: str):
    """Ovoz menyusi klaviaturasi — klon holati bilan birga.

    Klon namunasi bormi va klon rejimi yoqilganmi tekshiradi. Xizmat o'chiq
    bo'lsa, klon varianti ko'rsatilmaydi (xato bermaydi).
    """
    clone_on = await repo.get_clone_mode(user_id)
    has_clone = False
    try:
        if await xtts_client.is_available():
            has_clone = await xtts_client.has_voice(user_id)
    except xtts_client.XTTSUnavailable:
        has_clone = False
    # Klon namunasi yo'q bo'lsa, rejim ham yoqilgan bo'lmasligi kerak
    if not has_clone:
        clone_on = False
    return keyboards.voice_menu(current, clone_on=clone_on, has_clone=has_clone)


@router.message(F.text == keyboards.BTN_HELP)
async def btn_help(message: Message) -> None:
    await message.answer(texts.help_text())


# ──────────────────────────── Callback (tugmalar) ────────────────────────────

@router.callback_query(F.data == "menu:main")
async def cb_menu_main(callback: CallbackQuery) -> None:
    await callback.message.edit_text(texts.menu_title(), reply_markup=keyboards.main_menu())
    await callback.answer()


@router.callback_query(F.data == "menu:voice")
async def cb_menu_voice(callback: CallbackQuery) -> None:
    prefs = await repo.get_or_create_user(callback.from_user.id)
    kb = await _voice_menu_kb(callback.from_user.id, prefs["voice"])
    await callback.message.edit_text(texts.choose_voice(), reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data == "menu:speed")
async def cb_menu_speed(callback: CallbackQuery) -> None:
    prefs = await repo.get_or_create_user(callback.from_user.id)
    await callback.message.edit_text(
        texts.choose_speed(), reply_markup=keyboards.speed_menu(prefs["speed"])
    )
    await callback.answer()


@router.callback_query(F.data == "menu:effect")
async def cb_menu_effect(callback: CallbackQuery) -> None:
    prefs = await repo.get_or_create_user(callback.from_user.id)
    await callback.message.edit_text(
        texts.choose_effect(), reply_markup=keyboards.effect_menu(prefs["effect"])
    )
    await callback.answer()


@router.callback_query(F.data == "menu:settings")
async def cb_menu_settings(callback: CallbackQuery) -> None:
    prefs = await repo.get_or_create_user(callback.from_user.id)
    await callback.message.edit_text(
        texts.settings_summary(prefs), reply_markup=keyboards.main_menu()
    )
    await callback.answer()


@router.callback_query(F.data.startswith("set:"))
async def cb_set_value(callback: CallbackQuery) -> None:
    """Sozlamani o'rnatish: set:<category>:<key>"""
    _, category, key = callback.data.split(":", 2)
    user_id = callback.from_user.id

    if category == "voice" and key in VOICES:
        await repo.update_settings(user_id, voice=key)
        # Oddiy ovoz tanlandi — klon rejimini o'chiramiz (ular bir-birini istisno qiladi).
        # Bu "klon yoqilib qolish" bagini oldini oladi.
        await repo.set_clone_mode(user_id, False)
        opt = VOICES[key]
        kb = await _voice_menu_kb(user_id, key)
        await callback.message.edit_text(texts.choose_voice(), reply_markup=kb)
        await callback.answer(f"{opt.emoji} {opt.label} tanlandi")

    elif category == "speed" and key in SPEEDS:
        await repo.update_settings(user_id, speed=key)
        opt = SPEEDS[key]
        await callback.message.edit_text(
            texts.choose_speed(), reply_markup=keyboards.speed_menu(key)
        )
        await callback.answer(f"{opt.emoji} {opt.label} tanlandi")

    elif category == "effect" and key in EFFECTS:
        await repo.update_settings(user_id, effect=key)
        opt = EFFECTS[key]
        await callback.message.edit_text(
            texts.choose_effect(), reply_markup=keyboards.effect_menu(key)
        )
        await callback.answer(f"{opt.emoji} {opt.label} tanlandi")
    else:
        await callback.answer("Noma'lum sozlama", show_alert=True)


# ──────────────────────────── Balansni to'ldirish (foydalanuvchi) ────────────────────────────

@router.callback_query(F.data == "topup:start")
async def cb_topup_start(callback: CallbackQuery, state: FSMContext) -> None:
    await repo.get_or_create_user(callback.from_user.id)
    await state.set_state(TopUpStates.amount)
    await callback.message.answer(texts.topup_ask_amount(), reply_markup=keyboards.topup_cancel_menu())
    await callback.answer()


@router.callback_query(F.data == "topup:cancel")
async def cb_topup_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.answer("✖️ To'ldirish bekor qilindi.")
    await callback.answer()


@router.message(TopUpStates.amount, F.text)
async def topup_amount(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").strip().replace(" ", "")
    if not raw.isdigit():
        await message.answer(texts.topup_bad_amount(settings.min_topup), reply_markup=keyboards.topup_cancel_menu())
        return
    amount = int(raw)
    if amount < settings.min_topup:
        await message.answer(texts.topup_bad_amount(settings.min_topup), reply_markup=keyboards.topup_cancel_menu())
        return
    await state.update_data(amount=amount)
    await state.set_state(TopUpStates.receipt)
    await message.answer(
        texts.topup_intro(
            settings.payment_card, settings.payment_card_holder,
            settings.tts_price, settings.min_topup,
        ),
        reply_markup=keyboards.topup_cancel_menu(),
    )


@router.message(TopUpStates.receipt, F.photo)
async def topup_receipt(message: Message, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    amount = int(data.get("amount", 0))
    await state.clear()

    file_id = message.photo[-1].file_id
    user_id, username, first_name = _profile(message)
    topup_id = await repo.create_topup(user_id, amount, receipt_file_id=file_id)

    await message.answer(texts.topup_submitted(amount))
    await _notify_admins_topup(bot, topup_id, user_id, username, first_name, amount, file_id)


@router.message(TopUpStates.receipt)
async def topup_receipt_invalid(message: Message) -> None:
    await message.answer(texts.topup_need_receipt(), reply_markup=keyboards.topup_cancel_menu())


async def _notify_admins_topup(
    bot: Bot, topup_id: int, user_id: int,
    username: str | None, first_name: str | None, amount: int, file_id: str,
) -> None:
    """Barcha adminlarga yangi to'ldirish so'rovi haqida xabar yuboradi."""
    uname = f"@{username}" if username else (first_name or "—")
    caption = (
        "💸 <b>Yangi to'ldirish so'rovi</b>\n\n"
        f"👤 Foydalanuvchi: {uname}\n"
        f"🆔 ID: <code>{user_id}</code>\n"
        f"💵 Summa: <b>{texts.fmt_money(amount)} so'm</b>\n"
        f"🧾 So'rov #{topup_id}"
    )
    for admin_id in settings.admin_ids:
        try:
            await bot.send_photo(
                admin_id, file_id, caption=caption,
                reply_markup=keyboards.topup_review_menu(topup_id),
            )
        except Exception as e:  # noqa: BLE001
            logger.warning("Adminga to'ldirish xabarini yuborishda xato (id=%s): %s", admin_id, e)


@router.callback_query(F.data.startswith("topup:approve:"))
async def cb_topup_approve(callback: CallbackQuery, bot: Bot) -> None:
    if not settings.is_admin(callback.from_user.id):
        await callback.answer("Ruxsat yo'q.", show_alert=True)
        return
    topup_id = int(callback.data.split(":")[-1])
    result = await repo.decide_topup(topup_id, approve=True)
    await _finish_topup_review(callback, bot, result, approved=True)


@router.callback_query(F.data.startswith("topup:reject:"))
async def cb_topup_reject(callback: CallbackQuery, bot: Bot) -> None:
    if not settings.is_admin(callback.from_user.id):
        await callback.answer("Ruxsat yo'q.", show_alert=True)
        return
    topup_id = int(callback.data.split(":")[-1])
    result = await repo.decide_topup(topup_id, approve=False)
    await _finish_topup_review(callback, bot, result, approved=False)


async def _finish_topup_review(
    callback: CallbackQuery, bot: Bot, result: dict | None, approved: bool,
) -> None:
    if result is None:
        await callback.answer("So'rov topilmadi.", show_alert=True)
        return
    if result.get("already"):
        await callback.answer("Bu so'rov allaqachon ko'rib chiqilgan.", show_alert=True)
        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except Exception:  # noqa: BLE001
            pass
        return

    amount = result["amount"]
    target_user = result["user_id"]
    # Admin xabaridagi tugmalarni olib tashlaymiz va natijani yozamiz
    mark = "✅ Tasdiqlandi" if approved else "❌ Rad etildi"
    try:
        await callback.message.edit_caption(
            caption=(callback.message.caption or "") + f"\n\n<b>{mark}</b>",
            reply_markup=None,
        )
    except Exception:  # noqa: BLE001
        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except Exception:  # noqa: BLE001
            pass

    # Foydalanuvchiga xabar
    try:
        if approved:
            await bot.send_message(target_user, texts.topup_approved(amount, result["new_balance"]))
        else:
            await bot.send_message(target_user, texts.topup_rejected(amount))
    except Exception as e:  # noqa: BLE001
        logger.warning("Foydalanuvchiga to'ldirish natijasini yuborishda xato: %s", e)

    await callback.answer("Bajarildi ✅" if approved else "Rad etildi")


# ──────────────────────────── Promokod (foydalanuvchi) ────────────────────────────

@router.callback_query(F.data == "promo:start")
async def cb_promo_start(callback: CallbackQuery, state: FSMContext) -> None:
    await repo.get_or_create_user(callback.from_user.id)
    await state.set_state(PromoStates.code)
    await callback.message.answer(texts.promo_ask_code(), reply_markup=keyboards.promo_cancel_menu())
    await callback.answer()


@router.callback_query(F.data == "promo:cancel")
async def cb_promo_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.answer("✖️ Bekor qilindi.")
    await callback.answer()


@router.message(PromoStates.code, F.text)
async def promo_code(message: Message, state: FSMContext) -> None:
    code = (message.text or "").strip()
    user_id, username, first_name = _profile(message)
    await repo.get_or_create_user(user_id, username, first_name)
    result = await repo.redeem_promocode(user_id, code)
    if result["status"] == "ok":
        await state.clear()
        await message.answer(texts.promo_redeemed(result["amount"], result["new_balance"]))
    else:
        # Holatni saqlaymiz — foydalanuvchi boshqa kod kiritishi mumkin
        await message.answer(
            texts.promo_error(result["status"]),
            reply_markup=keyboards.promo_cancel_menu(),
        )


# ──────────────────────────── Ovoz klonlash (foydalanuvchi) ────────────────────────────

@router.callback_query(F.data == "clone:record")
async def cb_clone_record(callback: CallbackQuery) -> None:
    """Ovoz yozishdan oldin roziqlik (consent) so'raydi."""
    await callback.message.answer(texts.clone_consent(), reply_markup=keyboards.clone_consent_menu())
    await callback.answer()


@router.callback_query(F.data == "clone:consent")
async def cb_clone_consent(callback: CallbackQuery, state: FSMContext) -> None:
    """Roziqlikdan keyin ovoz namunasini so'raydi."""
    await state.set_state(CloneStates.sample)
    await callback.message.answer(
        texts.clone_ask_sample(settings.voice_sample_min_seconds),
        reply_markup=keyboards.clone_cancel_menu(),
    )
    await callback.answer()


@router.callback_query(F.data == "clone:cancel")
async def cb_clone_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.answer("✖️ Bekor qilindi.")
    await callback.answer()


@router.callback_query(F.data == "clone:append")
async def cb_clone_append(callback: CallbackQuery, state: FSMContext) -> None:
    """Mavjud ovozga qo'shimcha namuna qo'shish (sifatni oshirish)."""
    await state.set_state(CloneStates.append_sample)
    await callback.message.answer(
        texts.clone_ask_sample(settings.voice_sample_min_seconds),
        reply_markup=keyboards.clone_cancel_menu(),
    )
    await callback.answer()


@router.callback_query(F.data == "clone:menu")
async def cb_clone_menu(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await _show_clone_menu(callback.message, callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data == "clone:enable")
async def cb_clone_enable(callback: CallbackQuery) -> None:
    try:
        if not await xtts_client.has_voice(callback.from_user.id):
            await callback.answer()
            await callback.message.answer(texts.clone_no_voice())
            return
    except xtts_client.XTTSUnavailable:
        await callback.answer()
        await callback.message.answer(texts.clone_unavailable())
        return
    await repo.set_clone_mode(callback.from_user.id, True)
    await callback.answer("🎭 Klon ovozi tanlandi")
    # Agar ovoz menyusidan chaqirilgan bo'lsa — o'sha menyuni yangilaymiz
    try:
        prefs = await repo.get_or_create_user(callback.from_user.id)
        kb = await _voice_menu_kb(callback.from_user.id, prefs["voice"])
        await callback.message.edit_text(texts.choose_voice(), reply_markup=kb)
    except Exception:  # noqa: BLE001
        # Boshqa menyudan chaqirilgan bo'lsa — oddiy tasdiq
        await callback.message.answer(texts.clone_enabled())


@router.callback_query(F.data == "clone:disable")
async def cb_clone_disable(callback: CallbackQuery) -> None:
    await repo.set_clone_mode(callback.from_user.id, False)
    await callback.answer("Klon rejimi o'chirildi")
    await callback.message.answer(texts.clone_disabled())


@router.callback_query(F.data == "clone:delete")
async def cb_clone_delete(callback: CallbackQuery) -> None:
    await xtts_client.delete_voice(callback.from_user.id)
    await repo.set_clone_mode(callback.from_user.id, False)
    await callback.answer("O'chirildi")
    await callback.message.answer(texts.clone_deleted())


@router.message(CloneStates.sample, F.voice | F.audio)
async def clone_sample(message: Message, state: FSMContext, bot: Bot) -> None:
    """Birinchi ovoz namunasi (yangi ovoz — eskisini almashtiradi)."""
    await state.clear()
    await _process_enroll(message, bot, append=False)


@router.message(CloneStates.append_sample, F.voice | F.audio)
async def clone_append_sample(message: Message, state: FSMContext, bot: Bot) -> None:
    """Qo'shimcha namuna (sifatni oshiradi — mavjud ovozga qo'shiladi)."""
    await state.clear()
    await _process_enroll(message, bot, append=True)


async def _process_enroll(message: Message, bot: Bot, append: bool) -> None:
    """Ovoz namunasini qabul qilib, WAV ga aylantirib, xizmatga yuboradi."""
    media = message.voice or message.audio
    duration = getattr(media, "duration", 0) or 0
    if duration < settings.voice_sample_min_seconds:
        await message.answer(texts.clone_bad_sample(settings.voice_sample_min_seconds))
        return

    status = await message.answer(texts.clone_enrolling())
    try:
        file = await bot.get_file(media.file_id)
        buf = await bot.download_file(file.file_path)
        audio_bytes = buf.read()
        # Telegram voice/audio (OGG/MP3) ni XTTS uchun mono WAV ga aylantiramiz.
        src_suffix = Path(file.file_path or "").suffix or ".ogg"
        wav_bytes = await audio.to_wav_mono(audio_bytes, src_suffix)
        result = await xtts_client.enroll(
            message.from_user.id, wav_bytes, f"{message.from_user.id}.wav", append=append
        )
        await repo.set_clone_mode(message.from_user.id, True)
        try:
            await status.delete()
        except Exception:  # noqa: BLE001
            pass
        dur = result.get("duration") if isinstance(result, dict) else None
        await message.answer(
            texts.clone_enrolled(dur), reply_markup=keyboards.clone_after_enroll_menu()
        )
    except xtts_client.EnrollError as e:
        try:
            await status.edit_text(texts.clone_bad_sample(settings.voice_sample_min_seconds))
        except Exception:  # noqa: BLE001
            await message.answer(texts.clone_bad_sample(settings.voice_sample_min_seconds))
        logger.info("Enroll rad etildi (user=%s): %s", message.from_user.id, e)
    except xtts_client.XTTSUnavailable:
        try:
            await status.edit_text(texts.clone_unavailable())
        except Exception:  # noqa: BLE001
            await message.answer(texts.clone_unavailable())
    except Exception as e:  # noqa: BLE001
        logger.exception("Enroll xatosi (user=%s): %s", message.from_user.id, e)
        try:
            await status.edit_text(texts.gen_error())
        except Exception:  # noqa: BLE001
            await message.answer(texts.gen_error())


@router.message(CloneStates.sample)
@router.message(CloneStates.append_sample)
async def clone_sample_invalid(message: Message) -> None:
    await message.answer(texts.clone_ask_sample(settings.voice_sample_min_seconds))


# ──────────────────────────── Matn ishlovchisi ────────────────────────────

@router.message(StateFilter(None), F.text & ~F.text.startswith("/") & ~F.text.in_(keyboards.REPLY_BUTTONS))
async def handle_text(message: Message, throttled: bool = False) -> None:
    if throttled:
        await message.answer(texts.rate_limited())
        return

    text = (message.text or "").strip()
    if not text:
        await message.answer(texts.empty_text())
        return

    if len(text) > settings.max_text_length:
        await message.answer(texts.too_long(settings.max_text_length))
        return

    user_id, username, first_name = _profile(message)
    prefs = await repo.get_or_create_user(user_id, username, first_name)

    # Parallel ishlov himoyasi: bir foydalanuvchi bitta vaqtda bitta TTS
    if user_id in _processing_users:
        await message.answer(texts.rate_limited())
        return
    _processing_users.add(user_id)

    # Balansni tekshirish va yechish (TTS narxi config.tts_price)
    price = settings.tts_price
    ok, balance = await repo.charge_for_tts(user_id, price)
    if not ok:
        _processing_users.discard(user_id)
        await message.answer(
            texts.insufficient_balance(balance, price),
            reply_markup=keyboards.balance_menu(),
        )
        return

    # Klon rejimi yoqilganmi — agar ha, klonlangan ovozda o'qiymiz
    use_clone = await repo.get_clone_mode(user_id)

    status = await message.answer(texts.clone_generating() if use_clone else texts.generating())
    await message.bot.send_chat_action(message.chat.id, "record_voice")

    audio_path = None
    voice_path = None
    charged = True  # pul yechildi; muvaffaqiyatsizlikda qaytariladi
    try:
        if use_clone:
            audio_path = settings.temp_dir / f"clone_{user_id}_{uuid.uuid4().hex}.wav"
            await xtts_client.clone(user_id, text, audio_path)
        else:
            audio_path = await audio.synthesize(
                text, prefs["voice"], prefs["speed"], prefs["effect"]
            )
        # Telegram voice xabari uchun haqiqiy OGG/Opus ga kodlaymiz
        # (aks holda WAV/MP3 ni '.ogg' deb yuborish shovqin/buzilish beradi).
        voice_path = await audio.to_voice_ogg(audio_path)
        data = voice_path.read_bytes()
        await message.answer_voice(BufferedInputFile(data, filename="voice.ogg"))
        charged = False  # muvaffaqiyat — pul qaytarilmaydi
        await repo.record_usage(
            user_id, len(text), prefs["voice"], prefs["speed"], prefs["effect"]
        )
        try:
            await status.delete()
        except Exception:  # noqa: BLE001
            pass
    except xtts_client.XTTSUnavailable:
        try:
            await status.edit_text(texts.clone_unavailable())
        except Exception:  # noqa: BLE001
            await message.answer(texts.clone_unavailable())
    except Exception as e:  # noqa: BLE001
        logger.exception("TTS xatolik (user=%s): %s", user_id, e)
        try:
            await status.edit_text(texts.gen_error())
        except Exception:  # noqa: BLE001
            await message.answer(texts.gen_error())
    finally:
        # Pul yechilgan-u natija berilmagan bo'lsa — qaytaramiz
        if charged:
            try:
                await repo.adjust_balance(user_id, price)
            except Exception:  # noqa: BLE001
                logger.exception("Pulni qaytarishda xato (user=%s)", user_id)
        if audio_path is not None:
            audio.cleanup(audio_path)
        if voice_path is not None and voice_path != audio_path:
            audio.cleanup(voice_path)
        _processing_users.discard(user_id)
