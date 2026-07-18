"""Inline va reply klaviaturalar (tugmalar)."""
from __future__ import annotations

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder

from .config import EFFECTS, SPEEDS, VOICES


# ──────────────────────────── Doimiy pastki menyu yorliqlari ────────────────────────────
# Bu matnlar reply tugma sifatida yuboriladi va handlerlarda aynan shu matn bo'yicha ushlanadi.
BTN_VOICE = "🎤 Ovoz"
BTN_SPEED = "⚡ Tezlik"
BTN_EFFECT = "🎵 Effekt"
BTN_SETTINGS = "⚙️ Sozlamalar"
BTN_BALANCE = "💰 Balans"
BTN_PROMO = "🎁 Promokod"
BTN_CLONE = "🎭 Ovoz klonlash"
BTN_HELP = "📖 Yordam"

# Barcha reply-tugma matnlari (matn handleridan ajratish uchun)
REPLY_BUTTONS = {BTN_VOICE, BTN_SPEED, BTN_EFFECT, BTN_SETTINGS, BTN_BALANCE, BTN_PROMO, BTN_CLONE, BTN_HELP}


def reply_menu() -> ReplyKeyboardMarkup:
    """Doimiy pastki menyu (xabar maydoni tepasida turadi)."""
    kb = ReplyKeyboardBuilder()
    kb.row(KeyboardButton(text=BTN_VOICE), KeyboardButton(text=BTN_SPEED))
    kb.row(KeyboardButton(text=BTN_EFFECT), KeyboardButton(text=BTN_SETTINGS))
    kb.row(KeyboardButton(text=BTN_CLONE))
    kb.row(KeyboardButton(text=BTN_BALANCE), KeyboardButton(text=BTN_PROMO))
    kb.row(KeyboardButton(text=BTN_HELP))
    return kb.as_markup(resize_keyboard=True, input_field_placeholder="Matn yuboring yoki menyudan tanlang...")


def _check(active: bool) -> str:
    return "✅ " if active else ""


def main_menu() -> InlineKeyboardMarkup:
    """Asosiy sozlamalar menyusi."""
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="🎤 Ovoz", callback_data="menu:voice"),
        InlineKeyboardButton(text="⚡ Tezlik", callback_data="menu:speed"),
    )
    kb.row(
        InlineKeyboardButton(text="🎵 Effekt", callback_data="menu:effect"),
        InlineKeyboardButton(text="⚙️ Sozlamalar", callback_data="menu:settings"),
    )
    return kb.as_markup()


def voice_menu(current: str, clone_on: bool = False, has_clone: bool = False) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for key, opt in VOICES.items():
        # Klon yoqilgan bo'lsa, oddiy ovozlarda belgi ko'rsatilmaydi
        active = (not clone_on) and (key == current)
        kb.row(InlineKeyboardButton(
            text=f"{_check(active)}{opt.emoji} {opt.label}",
            callback_data=f"set:voice:{key}",
        ))
    # Klon ovozi varianti (faqat namuna mavjud bo'lsa)
    if has_clone:
        kb.row(InlineKeyboardButton(
            text=f"{_check(clone_on)}🎭 Mening ovozim (klon)",
            callback_data="clone:enable",
        ))
    kb.row(InlineKeyboardButton(text="⬅️ Orqaga", callback_data="menu:main"))
    return kb.as_markup()


def speed_menu(current: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for key, opt in SPEEDS.items():
        kb.button(
            text=f"{_check(key == current)}{opt.emoji} {opt.label}",
            callback_data=f"set:speed:{key}",
        )
    kb.adjust(2)
    kb.row(InlineKeyboardButton(text="⬅️ Orqaga", callback_data="menu:main"))
    return kb.as_markup()


def effect_menu(current: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for key, opt in EFFECTS.items():
        kb.button(
            text=f"{_check(key == current)}{opt.emoji} {opt.label}",
            callback_data=f"set:effect:{key}",
        )
    kb.adjust(2)
    kb.row(InlineKeyboardButton(text="⬅️ Orqaga", callback_data="menu:main"))
    return kb.as_markup()


# ──────────────────────────── Balans / to'ldirish ────────────────────────────

def balance_menu() -> InlineKeyboardMarkup:
    """Balans xabari ostidagi 'to'ldirish' tugmasi."""
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="➕ Balansni to'ldirish", callback_data="topup:start"))
    return kb.as_markup()


def topup_cancel_menu() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="✖️ Bekor qilish", callback_data="topup:cancel"))
    return kb.as_markup()


def promo_cancel_menu() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="✖️ Bekor qilish", callback_data="promo:cancel"))
    return kb.as_markup()


def topup_review_menu(topup_id: int) -> InlineKeyboardMarkup:
    """Admin uchun: to'ldirish so'rovini tasdiqlash/rad etish."""
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="✅ Tasdiqlash", callback_data=f"topup:approve:{topup_id}"),
        InlineKeyboardButton(text="❌ Rad etish", callback_data=f"topup:reject:{topup_id}"),
    )
    return kb.as_markup()


# ──────────────────────────── Ovoz klonlash ────────────────────────────

def clone_intro_menu(has_voice: bool, clone_on: bool) -> InlineKeyboardMarkup:
    """Klonlash bo'limining asosiy menyusi."""
    kb = InlineKeyboardBuilder()
    if has_voice:
        # Klon rejimini yoqish/o'chirish
        if clone_on:
            kb.row(InlineKeyboardButton(text="🔇 Klon rejimini o'chirish", callback_data="clone:disable"))
        else:
            kb.row(InlineKeyboardButton(text="🎭 Klon rejimini yoqish", callback_data="clone:enable"))
        kb.row(InlineKeyboardButton(text="🔄 Ovozni qayta yozish", callback_data="clone:record"))
        kb.row(InlineKeyboardButton(text="🗑 Ovoz namunamni o'chirish", callback_data="clone:delete"))
    else:
        kb.row(InlineKeyboardButton(text="🎙 Ovoz namunamni yuborish", callback_data="clone:record"))
    return kb.as_markup()


def clone_consent_menu() -> InlineKeyboardMarkup:
    """Roziqlik (consent) tasdiqlash menyusi."""
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="✅ Roziman, davom etish", callback_data="clone:consent"))
    kb.row(InlineKeyboardButton(text="✖️ Bekor qilish", callback_data="clone:cancel"))
    return kb.as_markup()


def clone_cancel_menu() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="✖️ Bekor qilish", callback_data="clone:cancel"))
    return kb.as_markup()


def clone_after_enroll_menu() -> InlineKeyboardMarkup:
    """Namuna saqlangach: qo'shimcha namuna qo'shish yoki menyuga qaytish."""
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="➕ Yana namuna qo'shish", callback_data="clone:append"))
    kb.row(InlineKeyboardButton(text="🎭 Klonlash menyusi", callback_data="clone:menu"))
    return kb.as_markup()
