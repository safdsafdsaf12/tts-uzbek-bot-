"""Admin panel: statistika, foydalanuvchilar boshqaruvi, broadcast.

Faqat .env dagi ADMIN_IDS ro'yxatidagi foydalanuvchilar kira oladi.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import BaseFilter, Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder

from . import keyboards
from .config import settings
from .db import repo

logger = logging.getLogger(__name__)

# Faqat adminlarga ishlaydigan router (filtr quyida qo'shiladi)
router = Router(name="admin")


# ──────────────────────────── Kirish filtri ────────────────────────────

class AdminFilter(BaseFilter):
    """Faqat ADMIN_IDS ro'yxatidagi foydalanuvchilarni o'tkazadi."""

    async def __call__(self, event: Message | CallbackQuery) -> bool:
        user = event.from_user
        return user is not None and settings.is_admin(user.id)


# Router darajasida filtr — barcha admin handlerlari uchun
router.message.filter(AdminFilter())
router.callback_query.filter(AdminFilter())


# ──────────────────────────── FSM holatlari ────────────────────────────

class AdminStates(StatesGroup):
    mode = State()           # admin rejimi (panel ochiq, foydalanuvchi roli o'chiq)
    broadcast = State()      # broadcast matnini kutish
    find_user = State()      # qidiriladigan user_id ni kutish
    ban_user = State()       # ban qilinadigan user_id ni kutish
    unban_user = State()     # unban qilinadigan user_id ni kutish
    add_user = State()       # qo'shiladigan user: "<id> [balans]"
    del_user = State()       # o'chiriladigan user_id
    bal_add = State()        # balansga qo'shish: "<id|@username> <summa>"
    bal_sub = State()        # balansdan ayirish
    bal_set = State()        # balansni o'rnatish
    promo_new = State()      # yangi promokod: "<KOD> <summa> [limit]"
    promo_del = State()      # o'chiriladigan promokod


# Admin "ish" holatlari (input kutadigan) — bularda matn handler maxsus ishlaydi
ADMIN_INPUT_STATES = (
    AdminStates.broadcast, AdminStates.find_user, AdminStates.ban_user,
    AdminStates.unban_user, AdminStates.add_user, AdminStates.del_user,
    AdminStates.bal_add, AdminStates.bal_sub,
    AdminStates.bal_set, AdminStates.promo_new, AdminStates.promo_del,
)


# ──────────────────────────── Klaviaturalar ────────────────────────────

def panel_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="📊 Statistika", callback_data="adm:stats"),
        InlineKeyboardButton(text="📣 Broadcast", callback_data="adm:broadcast"),
    )
    kb.row(
        InlineKeyboardButton(text="🆕 Yangi userlar", callback_data="adm:recent"),
        InlineKeyboardButton(text="🏆 Top userlar", callback_data="adm:top"),
    )
    kb.row(
        InlineKeyboardButton(text="🔍 User qidirish", callback_data="adm:find"),
        InlineKeyboardButton(text="💰 Balans", callback_data="adm:balance"),
    )
    kb.row(
        InlineKeyboardButton(text="➕ User qo'shish", callback_data="adm:add_user"),
        InlineKeyboardButton(text="🗑 User o'chirish", callback_data="adm:del_user"),
    )
    kb.row(
        InlineKeyboardButton(text="🎁 Promokodlar", callback_data="adm:promo"),
    )
    kb.row(
        InlineKeyboardButton(text="🚫 Ban", callback_data="adm:ban"),
        InlineKeyboardButton(text="✅ Unban", callback_data="adm:unban"),
    )
    kb.row(
        InlineKeyboardButton(text="🚪 Admin rejimidan chiqish", callback_data="adm:quit"),
    )
    return kb.as_markup()


def promo_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="➕ Yangi promokod", callback_data="adm:promo_new"),
        InlineKeyboardButton(text="📋 Ro'yxat", callback_data="adm:promo_list"),
    )
    kb.row(InlineKeyboardButton(text="🗑 O'chirish", callback_data="adm:promo_del"))
    kb.row(InlineKeyboardButton(text="⬅️ Admin panel", callback_data="adm:panel"))
    return kb.as_markup()


def balance_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="➕ Qo'shish", callback_data="adm:bal_add"),
        InlineKeyboardButton(text="➖ Ayirish", callback_data="adm:bal_sub"),
    )
    kb.row(
        InlineKeyboardButton(text="✏️ O'rnatish", callback_data="adm:bal_set"),
        InlineKeyboardButton(text="🏆 Top balanslar", callback_data="adm:bal_top"),
    )
    kb.row(InlineKeyboardButton(text="🧾 To'ldirish so'rovlari", callback_data="adm:topups"))
    kb.row(InlineKeyboardButton(text="⬅️ Admin panel", callback_data="adm:panel"))
    return kb.as_markup()


def back_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="⬅️ Admin panel", callback_data="adm:panel"))
    return kb.as_markup()


def cancel_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="✖️ Bekor qilish", callback_data="adm:panel"))
    return kb.as_markup()


def confirm_broadcast_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="✅ Yuborish", callback_data="adm:bc_send"),
        InlineKeyboardButton(text="✖️ Bekor", callback_data="adm:panel"),
    )
    return kb.as_markup()


# ──────────────────────────── Matn yordamchilari ────────────────────────────

def _fmt_dt(dt: datetime | None) -> str:
    if not dt:
        return "—"
    return dt.strftime("%Y-%m-%d %H:%M")


def _fmt_money(value: int) -> str:
    """Sonni mingliklarga ajratib ko'rsatadi: 1500000 -> '1 500 000'."""
    return f"{int(value):,}".replace(",", " ")


def _esc(text: str | None) -> str:
    """HTML maxsus belgilarini xavfsizlaydi."""
    if not text:
        return "—"
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _user_mention(u: dict) -> str:
    """Foydalanuvchini ko'rsatadi: @username bo'lsa o'sha, bo'lmasa ism (profilga
    bosiladigan havola), u ham bo'lmasa ID havola."""
    uid = u["user_id"]
    if u.get("username"):
        return f"@{u['username']}"
    name = _esc(u.get("first_name")) if u.get("first_name") else f"ID {uid}"
    return f'<a href="tg://user?id={uid}">{name}</a>'


def _user_line(u: dict) -> str:
    flag = "🚫" if u.get("is_banned") else "👤"
    return f"{flag} {_user_mention(u)} · <code>{u['user_id']}</code> · {u['requests']} so'rov"


def panel_text() -> str:
    return (
        "🛠 <b>Admin panel</b>\n\n"
        "Quyidagi bo'limlardan birini tanlang:"
    )


def admin_enter_text() -> str:
    return (
        "🛠 <b>Admin rejimi yoqildi</b>\n\n"
        "Siz to'liq admin rejimidasiz — yuborgan matnlaringiz endi ovozga "
        "aylantirilmaydi. Faqat admin amallari ishlaydi.\n\n"
        "Chiqish: 🚪 tugmasi yoki <code>/admin quit</code>\n\n"
        "Quyidagi bo'limlardan birini tanlang:"
    )


def stats_text(s: dict) -> str:
    return (
        "📊 <b>Statistika</b>\n\n"
        f"👥 Jami foydalanuvchilar: <b>{s['total_users']}</b>\n"
        f"🆕 So'nggi 24 soatda yangi: <b>{s['new_24h']}</b>\n"
        f"🚫 Bloklangan: <b>{s['banned']}</b>\n"
        f"🎭 Klon rejimi yoqilgan: <b>{s['clone_users']}</b>\n\n"
        f"🔥 Faol (24 soat): <b>{s['active_24h']}</b>\n"
        f"📈 Faol (7 kun): <b>{s['active_7d']}</b>\n\n"
        f"💬 Jami so'rovlar: <b>{s['total_requests']}</b>\n"
        f"⏱ So'rovlar (24 soat): <b>{s['req_24h']}</b>\n"
        f"🔤 Jami belgilar: <b>{s['total_chars']:,}</b>".replace(",", " ")
    )


def user_card(u: dict) -> str:
    name = (
        f'<a href="tg://user?id={u["user_id"]}">{_esc(u.get("first_name"))}</a>'
        if u.get("first_name") else "—"
    )
    return (
        "🔍 <b>Foydalanuvchi</b>\n\n"
        f"🆔 ID: <code>{u['user_id']}</code>\n"
        f"👤 Ism: {name}\n"
        f"🔗 Username: {('@' + u['username']) if u.get('username') else '—'}\n"
        f"💬 So'rovlar: <b>{u['requests']}</b>\n"
        f"🔤 Belgilar: <b>{u['chars']}</b>\n"
        f"💰 Balans: <b>{_fmt_money(u.get('balance', 0))}</b>\n"
        f"🎤 Ovoz: {u['voice']} · ⚡ {u['speed']} · 🎵 {u['effect']}\n"
        f"🎭 Klon: {'yoqilgan' if u['clone_mode'] else 'yo`q'}\n"
        f"🚫 Bloklangan: {'ha' if u['is_banned'] else 'yo`q'}\n"
        f"📅 Ro'yxatdan o'tgan: {_fmt_dt(u.get('created_at'))}"
    )


# ──────────────────────────── Buyruq va panel ────────────────────────────

@router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext, command: CommandObject) -> None:
    arg = (command.args or "").strip().lower()
    if arg in ("quit", "exit", "chiqish", "off"):
        await _exit_admin_mode(message, state)
        return
    # Admin rejimiga kiramiz — foydalanuvchi roli o'chadi (matn TTS ga tushmaydi)
    await state.set_state(AdminStates.mode)
    await message.answer(admin_enter_text(), reply_markup=panel_kb())


async def _exit_admin_mode(message: Message, state: FSMContext) -> None:
    """Admin rejimidan chiqib, oddiy foydalanuvchi rejimiga qaytaradi."""
    await state.clear()
    await message.answer(
        "✅ <b>Admin rejimidan chiqdingiz.</b>\n\n"
        "Endi oddiy foydalanuvchi rejimidasiz — matn yuborsangiz ovozga aylantiriladi.\n"
        "Admin panelга qaytish: /admin",
        reply_markup=keyboards.reply_menu(),
    )


@router.callback_query(F.data == "adm:panel")
async def cb_panel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.mode)
    await _safe_edit(callback, panel_text(), panel_kb())
    await callback.answer()


@router.callback_query(F.data == "adm:quit")
async def cb_quit(callback: CallbackQuery, state: FSMContext) -> None:
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:  # noqa: BLE001
        pass
    await _exit_admin_mode(callback.message, state)
    await callback.answer("Admin rejimidan chiqildi")


@router.callback_query(F.data == "adm:stats")
async def cb_stats(callback: CallbackQuery) -> None:
    s = await repo.get_admin_stats()
    await _safe_edit(callback, stats_text(s), back_kb())
    await callback.answer()


@router.callback_query(F.data == "adm:recent")
async def cb_recent(callback: CallbackQuery) -> None:
    users = await repo.get_recent_users(limit=10)
    body = "\n".join(_user_line(u) for u in users) or "Hozircha foydalanuvchilar yo'q."
    await _safe_edit(callback, f"🆕 <b>So'nggi foydalanuvchilar</b>\n\n{body}", back_kb())
    await callback.answer()


@router.callback_query(F.data == "adm:top")
async def cb_top(callback: CallbackQuery) -> None:
    users = await repo.get_top_users(limit=10)
    body = "\n".join(_user_line(u) for u in users) or "Hozircha foydalanuvchilar yo'q."
    await _safe_edit(callback, f"🏆 <b>Eng faol foydalanuvchilar</b>\n\n{body}", back_kb())
    await callback.answer()


# ──────────────────────────── User qidirish ────────────────────────────

@router.callback_query(F.data == "adm:find")
async def cb_find(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.find_user)
    await _safe_edit(
        callback,
        "🔍 Foydalanuvchining <b>ID</b> raqamini yoki <b>@username</b> ini yuboring:",
        cancel_kb(),
    )
    await callback.answer()


@router.message(AdminStates.find_user)
async def on_find_user(message: Message, state: FSMContext) -> None:
    user = await _resolve_user(message.text)
    if user is None:
        # Holatni saqlaymiz — admin qayta to'g'ri ID/username yuborishi mumkin
        await message.answer(
            "❌ Foydalanuvchi topilmadi. ID yoki @username ni qaytadan yuboring.",
            reply_markup=cancel_kb(),
        )
        return
    await state.set_state(AdminStates.mode)
    await message.answer(user_card(user), reply_markup=_user_actions_kb(user))


def _user_actions_kb(user: dict) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if user["is_banned"]:
        kb.row(InlineKeyboardButton(
            text="✅ Blokdan chiqarish", callback_data=f"adm:do_unban:{user['user_id']}"
        ))
    else:
        kb.row(InlineKeyboardButton(
            text="🚫 Bloklash", callback_data=f"adm:do_ban:{user['user_id']}"
        ))
    kb.row(InlineKeyboardButton(
        text="🗑 Foydalanuvchini o'chirish", callback_data=f"adm:do_del:{user['user_id']}"
    ))
    kb.row(InlineKeyboardButton(text="⬅️ Admin panel", callback_data="adm:panel"))
    return kb.as_markup()


def _confirm_del_kb(user_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="✅ Ha, o'chirish", callback_data=f"adm:do_del_yes:{user_id}"),
        InlineKeyboardButton(text="✖️ Bekor", callback_data="adm:panel"),
    )
    return kb.as_markup()


# ──────────────────────────── User qo'shish / o'chirish ────────────────────────────

@router.callback_query(F.data == "adm:add_user")
async def cb_add_user(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.add_user)
    await _safe_edit(
        callback,
        "➕ <b>Foydalanuvchi qo'shish</b>\n\n"
        "Foydalanuvchi <b>ID</b> sini (ixtiyoriy boshlang'ich balans bilan) yuboring:\n"
        "<code>ID</code>  yoki  <code>ID balans</code>\n\n"
        "Misol: <code>123456789 5000</code>\n\n"
        "ℹ️ ID ni @userinfobot orqali bilib olish mumkin.",
        cancel_kb(),
    )
    await callback.answer()


@router.message(AdminStates.add_user)
async def on_add_user(message: Message, state: FSMContext) -> None:
    parts = (message.text or "").split()
    uid = _parse_int(parts[0]) if parts else None
    if uid is None or uid <= 0:
        await message.answer(
            "❌ Noto'g'ri ID. Faqat raqamli ID yuboring.\n\nMisol: <code>123456789 5000</code>",
            reply_markup=cancel_kb(),
        )
        return
    balance = _parse_int(parts[1]) if len(parts) >= 2 else 0
    if balance is None or balance < 0:
        balance = 0
    created, user = await repo.admin_create_user(uid, balance)
    await state.set_state(AdminStates.mode)
    if not created:
        await message.answer(
            f"⚠️ <code>{uid}</code> allaqachon mavjud.",
            reply_markup=_user_actions_kb(await repo.find_user(uid)),
        )
        return
    await message.answer(
        f"✅ <b>Foydalanuvchi qo'shildi!</b>\n\n"
        f"🆔 ID: <code>{uid}</code>\n"
        f"💰 Boshlang'ich balans: <b>{_fmt_money(balance)} so'm</b>",
        reply_markup=back_kb(),
    )


@router.callback_query(F.data == "adm:del_user")
async def cb_del_user(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.del_user)
    await _safe_edit(
        callback,
        "🗑 <b>Foydalanuvchini o'chirish</b>\n\n"
        "O'chiriladigan foydalanuvchi <b>ID</b> yoki <b>@username</b> ini yuboring:",
        cancel_kb(),
    )
    await callback.answer()


@router.message(AdminStates.del_user)
async def on_del_user(message: Message, state: FSMContext) -> None:
    user = await _resolve_user(message.text)
    if user is None:
        await message.answer(
            "❌ Foydalanuvchi topilmadi. ID yoki @username ni qaytadan yuboring.",
            reply_markup=cancel_kb(),
        )
        return
    await state.set_state(AdminStates.mode)
    await message.answer(
        "⚠️ <b>Tasdiqlang</b>\n\n"
        f"Quyidagi foydalanuvchi va uning barcha ma'lumotlari (balans, tarix) "
        f"butunlay o'chiriladi:\n\n{_user_line(user)}",
        reply_markup=_confirm_del_kb(user["user_id"]),
    )


@router.callback_query(F.data.startswith("adm:do_del:"))
async def cb_do_del(callback: CallbackQuery) -> None:
    uid = int(callback.data.split(":")[-1])
    user = await repo.find_user(uid)
    if user is None:
        await callback.answer("Topilmadi.", show_alert=True)
        return
    await _safe_edit(
        callback,
        "⚠️ <b>Tasdiqlang</b>\n\n"
        f"Quyidagi foydalanuvchi butunlay o'chiriladi:\n\n{_user_line(user)}",
        _confirm_del_kb(uid),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm:do_del_yes:"))
async def cb_do_del_yes(callback: CallbackQuery) -> None:
    uid = int(callback.data.split(":")[-1])
    if settings.is_admin(uid):
        await callback.answer("Adminni o'chirib bo'lmaydi.", show_alert=True)
        return
    ok = await repo.delete_user(uid)
    await callback.answer("O'chirildi 🗑" if ok else "Topilmadi")
    await _safe_edit(
        callback,
        f"🗑 Foydalanuvchi <code>{uid}</code> "
        + ("butunlay o'chirildi." if ok else "topilmadi."),
        back_kb(),
    )


# ──────────────────────────── Ban / Unban ────────────────────────────

@router.callback_query(F.data == "adm:ban")
async def cb_ban(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.ban_user)
    await _safe_edit(callback, "🚫 Bloklanadigan foydalanuvchi <b>ID</b> yoki <b>@username</b> ini yuboring:", cancel_kb())
    await callback.answer()


@router.callback_query(F.data == "adm:unban")
async def cb_unban(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.unban_user)
    await _safe_edit(callback, "✅ Blokdan chiqariladigan foydalanuvchi <b>ID</b> yoki <b>@username</b> ini yuboring:", cancel_kb())
    await callback.answer()


@router.message(AdminStates.ban_user)
async def on_ban_user(message: Message, state: FSMContext) -> None:
    if await _apply_ban(message, message.text, banned=True):
        await state.set_state(AdminStates.mode)


@router.message(AdminStates.unban_user)
async def on_unban_user(message: Message, state: FSMContext) -> None:
    if await _apply_ban(message, message.text, banned=False):
        await state.set_state(AdminStates.mode)


async def _apply_ban(message: Message, raw: str | None, banned: bool) -> bool:
    """Ban/unban qiladi. Muvaffaqiyatda True, validatsiya xatosida False qaytaradi."""
    user = await _resolve_user(raw)
    if user is None:
        await message.answer(
            "❌ Foydalanuvchi topilmadi. ID yoki @username ni qaytadan yuboring.",
            reply_markup=cancel_kb(),
        )
        return False
    uid = user["user_id"]
    if banned and settings.is_admin(uid):
        await message.answer("⚠️ Adminni bloklab bo'lmaydi. Boshqa foydalanuvchi yuboring.", reply_markup=cancel_kb())
        return False
    await repo.set_banned(uid, banned)
    word = "bloklandi 🚫" if banned else "blokdan chiqarildi ✅"
    await message.answer(
        f"Foydalanuvchi {_user_mention(user)} (<code>{uid}</code>) {word}.",
        reply_markup=back_kb(),
    )
    return True


@router.callback_query(F.data.startswith("adm:do_ban:"))
async def cb_do_ban(callback: CallbackQuery) -> None:
    uid = int(callback.data.split(":")[-1])
    if settings.is_admin(uid):
        await callback.answer("Adminni bloklab bo'lmaydi.", show_alert=True)
        return
    await repo.set_banned(uid, True)
    await callback.answer("Bloklandi 🚫")
    user = await repo.find_user(uid)
    if user:
        await _safe_edit(callback, user_card(user), _user_actions_kb(user))


@router.callback_query(F.data.startswith("adm:do_unban:"))
async def cb_do_unban(callback: CallbackQuery) -> None:
    uid = int(callback.data.split(":")[-1])
    await repo.set_banned(uid, False)
    await callback.answer("Blokdan chiqarildi ✅")
    user = await repo.find_user(uid)
    if user:
        await _safe_edit(callback, user_card(user), _user_actions_kb(user))


# ──────────────────────────── Broadcast (ommaviy xabar) ────────────────────────────

@router.callback_query(F.data == "adm:broadcast")
async def cb_broadcast(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.broadcast)
    await _safe_edit(
        callback,
        "📣 <b>Broadcast</b>\n\n"
        "Barcha foydalanuvchilarga yuboriladigan xabarni yuboring.\n"
        "HTML formatlash qo'llab-quvvatlanadi.",
        cancel_kb(),
    )
    await callback.answer()


@router.message(AdminStates.broadcast)
async def on_broadcast_text(message: Message, state: FSMContext) -> None:
    text = message.html_text if message.text else None
    if not text:
        await message.answer("❌ Faqat matnli xabar yuboring.", reply_markup=cancel_kb())
        return
    await state.update_data(broadcast_text=text)
    count = len(await repo.get_all_user_ids())
    await message.answer(
        f"📣 <b>Tasdiqlang</b>\n\nQuyidagi xabar <b>{count}</b> ta foydalanuvchiga yuboriladi:\n\n"
        f"➖➖➖➖➖\n{text}\n➖➖➖➖➖",
        reply_markup=confirm_broadcast_kb(),
    )


@router.callback_query(F.data == "adm:bc_send")
async def cb_broadcast_send(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    text = data.get("broadcast_text")
    # Ma'lumotni tozalaymiz, lekin admin rejimida qolamiz
    await state.set_data({})
    await state.set_state(AdminStates.mode)
    if not text:
        await _safe_edit(callback, "❌ Xabar topilmadi. Qaytadan urinib ko'ring.", back_kb())
        await callback.answer()
        return

    await _safe_edit(callback, "📤 Yuborilmoqda...", None)
    await callback.answer()

    user_ids = await repo.get_all_user_ids()
    sent, failed = await _do_broadcast(bot, user_ids, text)
    await callback.message.answer(
        f"✅ <b>Broadcast yakunlandi</b>\n\n"
        f"📨 Yuborildi: <b>{sent}</b>\n"
        f"⚠️ Yuborilmadi: <b>{failed}</b>",
        reply_markup=back_kb(),
    )


async def _do_broadcast(bot: Bot, user_ids: list[int], text: str) -> tuple[int, int]:
    """Xabarni navbatda yuboradi, Telegram limitlarini hisobga oladi."""
    sent = 0
    failed = 0
    for uid in user_ids:
        try:
            await bot.send_message(uid, text)
            sent += 1
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after)
            try:
                await bot.send_message(uid, text)
                sent += 1
            except Exception:  # noqa: BLE001
                failed += 1
        except TelegramForbiddenError:
            # Foydalanuvchi botni bloklagan
            failed += 1
        except Exception as e:  # noqa: BLE001
            logger.warning("Broadcast xato (user=%s): %s", uid, e)
            failed += 1
        # Telegram cheklovi: ~30 xabar/sekund
        await asyncio.sleep(0.05)
    return sent, failed


# ──────────────────────────── Balans ────────────────────────────

@router.callback_query(F.data == "adm:balance")
async def cb_balance(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.mode)
    totals = await repo.get_balance_totals()
    text = (
        "💰 <b>Balans boshqaruvi</b>\n\n"
        f"💳 Jami balans: <b>{_fmt_money(totals['total_balance'])}</b>\n"
        f"👥 Balansi bor foydalanuvchilar: <b>{totals['users_with_balance']}</b>\n\n"
        "Quyidagi amallardan birini tanlang:"
    )
    await _safe_edit(callback, text, balance_kb())
    await callback.answer()


@router.callback_query(F.data == "adm:bal_top")
async def cb_bal_top(callback: CallbackQuery) -> None:
    users = await repo.get_top_balances(limit=10)
    if users:
        lines = [
            f"💰 {_user_mention(u)} · <code>{u['user_id']}</code> · <b>{_fmt_money(u['balance'])}</b>"
            for u in users
        ]
        body = "\n".join(lines)
    else:
        body = "Hozircha balansi bor foydalanuvchi yo'q."
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="⬅️ Balans", callback_data="adm:balance"))
    await _safe_edit(callback, f"🏆 <b>Top balanslar</b>\n\n{body}", kb.as_markup())
    await callback.answer()


@router.callback_query(F.data == "adm:topups")
async def cb_topups(callback: CallbackQuery, bot) -> None:
    pending = await repo.get_pending_topups(limit=20)
    if not pending:
        await _safe_edit(callback, "🧾 <b>To'ldirish so'rovlari</b>\n\nKutayotgan so'rovlar yo'q.", _bal_back_kb())
        await callback.answer()
        return
    # Har bir kutayotgan so'rovni alohida kartochka qilib yuboramiz
    await callback.answer(f"{len(pending)} ta kutayotgan so'rov")
    for t in pending:
        user = await repo.find_user(t["user_id"])
        who = _user_mention(user) if user else f"<code>{t['user_id']}</code>"
        caption = (
            "💸 <b>To'ldirish so'rovi</b>\n\n"
            f"👤 {who}\n"
            f"🆔 <code>{t['user_id']}</code>\n"
            f"💵 Summa: <b>{_fmt_money(t['amount'])} so'm</b>\n"
            f"🧾 So'rov #{t['id']}"
        )
        kb = InlineKeyboardBuilder()
        kb.row(
            InlineKeyboardButton(text="✅ Tasdiqlash", callback_data=f"topup:approve:{t['id']}"),
            InlineKeyboardButton(text="❌ Rad etish", callback_data=f"topup:reject:{t['id']}"),
        )
        try:
            if t["receipt_file_id"]:
                await bot.send_photo(callback.from_user.id, t["receipt_file_id"], caption=caption, reply_markup=kb.as_markup())
            else:
                await bot.send_message(callback.from_user.id, caption, reply_markup=kb.as_markup())
        except Exception as e:  # noqa: BLE001
            logger.warning("To'ldirish so'rovini ko'rsatishda xato: %s", e)


@router.callback_query(F.data == "adm:bal_add")
async def cb_bal_add(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.bal_add)
    await _safe_edit(callback, _bal_prompt("qo'shish", "➕"), _bal_cancel_kb())
    await callback.answer()


@router.callback_query(F.data == "adm:bal_sub")
async def cb_bal_sub(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.bal_sub)
    await _safe_edit(callback, _bal_prompt("ayirish", "➖"), _bal_cancel_kb())
    await callback.answer()


@router.callback_query(F.data == "adm:bal_set")
async def cb_bal_set(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.bal_set)
    await _safe_edit(callback, _bal_prompt("o'rnatish", "✏️"), _bal_cancel_kb())
    await callback.answer()


@router.message(AdminStates.bal_add)
async def on_bal_add(message: Message, state: FSMContext) -> None:
    if await _apply_balance(message, message.text, mode="add"):
        await state.set_state(AdminStates.mode)


@router.message(AdminStates.bal_sub)
async def on_bal_sub(message: Message, state: FSMContext) -> None:
    if await _apply_balance(message, message.text, mode="sub"):
        await state.set_state(AdminStates.mode)


@router.message(AdminStates.bal_set)
async def on_bal_set(message: Message, state: FSMContext) -> None:
    if await _apply_balance(message, message.text, mode="set"):
        await state.set_state(AdminStates.mode)


def _bal_prompt(action: str, emoji: str) -> str:
    return (
        f"{emoji} <b>Balansni {action}</b>\n\n"
        "Foydalanuvchi va summani bitta qatorda yuboring:\n"
        "<code>ID summa</code>  yoki  <code>@username summa</code>\n\n"
        "Misol: <code>@Portal_Admin_1 5000</code>"
    )


def _bal_cancel_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="✖️ Bekor qilish", callback_data="adm:balance"))
    return kb.as_markup()


def _bal_back_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="⬅️ Balans", callback_data="adm:balance"))
    return kb.as_markup()


async def _apply_balance(message: Message, raw: str | None, mode: str) -> bool:
    """raw format: '<id|@username> <summa>'. mode: add/sub/set.

    Muvaffaqiyatda True, validatsiya xatosida False qaytaradi (holat saqlanadi).
    """
    parts = (raw or "").split()
    if len(parts) < 2:
        await message.answer(
            "❌ Format noto'g'ri. <code>ID summa</code> yoki <code>@username summa</code> ko'rinishida qaytadan yuboring.",
            reply_markup=_bal_cancel_kb(),
        )
        return False

    target, amount_raw = parts[0], parts[1]
    amount = _parse_int(amount_raw)
    if amount is None or amount < 0:
        await message.answer("❌ Summa noto'g'ri. Musbat butun son yuboring.", reply_markup=_bal_cancel_kb())
        return False

    user = await _resolve_user(target)
    if user is None:
        await message.answer(
            "❌ Foydalanuvchi topilmadi. ID yoki @username ni qaytadan yuboring.",
            reply_markup=_bal_cancel_kb(),
        )
        return False

    uid = user["user_id"]
    if mode == "add":
        new_balance = await repo.adjust_balance(uid, amount)
        verb = "qo'shildi"
    elif mode == "sub":
        new_balance = await repo.adjust_balance(uid, -amount)
        verb = "ayirildi"
    else:  # set
        new_balance = await repo.set_balance(uid, amount)
        verb = "o'rnatildi"

    await message.answer(
        f"✅ {_user_mention(user)} (<code>{uid}</code>) balansiga <b>{_fmt_money(amount)}</b> {verb}.\n"
        f"💰 Yangi balans: <b>{_fmt_money(new_balance or 0)}</b>",
        reply_markup=_bal_back_kb(),
    )
    return True


# ──────────────────────────── Promokodlar (admin) ────────────────────────────

@router.callback_query(F.data == "adm:promo")
async def cb_promo(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.mode)
    await _safe_edit(callback, _promo_panel_text(), promo_kb())
    await callback.answer()


def _promo_panel_text() -> str:
    return (
        "🎁 <b>Promokodlar</b>\n\n"
        "Promokod yarating — foydalanuvchilar uni kiritib qo'shimcha balans oladi.\n\n"
        "• <b>Yangi promokod</b> — kod, summa va limit belgilash\n"
        "• <b>Ro'yxat</b> — barcha kodlar va ulardan foydalanish\n"
        "• <b>O'chirish</b> — kodni faolsizlantirish"
    )


@router.callback_query(F.data == "adm:promo_new")
async def cb_promo_new(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.promo_new)
    await _safe_edit(
        callback,
        "➕ <b>Yangi promokod</b>\n\n"
        "Quyidagi formatda yuboring:\n"
        "<code>KOD summa [limit]</code>\n\n"
        "• <b>KOD</b> — promokod (masalan BONUS2024)\n"
        "• <b>summa</b> — beriladigan balans (so'm)\n"
        "• <b>limit</b> — necha kishi ishlata oladi (ixtiyoriy, 0 = cheksiz, standart 1)\n\n"
        "Misol: <code>BONUS2024 5000 100</code>",
        _promo_cancel_kb(),
    )
    await callback.answer()


@router.message(AdminStates.promo_new)
async def on_promo_new(message: Message, state: FSMContext) -> None:
    parts = (message.text or "").split()
    if len(parts) < 2:
        # Holatni TOZALAMAYMIZ — admin qayta to'g'ri yuborishi mumkin
        await message.answer(
            "❌ Format noto'g'ri. <code>KOD summa [limit]</code> ko'rinishida yuboring.\n\n"
            "Misol: <code>BONUS2024 5000 100</code>",
            reply_markup=_promo_cancel_kb(),
        )
        return
    code = parts[0]
    amount = _parse_int(parts[1])
    max_uses = _parse_int(parts[2]) if len(parts) >= 3 else 1
    if amount is None or amount <= 0:
        await message.answer(
            "❌ Summa noto'g'ri. Musbat son yuboring.\n\nMisol: <code>BONUS2024 5000 100</code>",
            reply_markup=_promo_cancel_kb(),
        )
        return
    if max_uses is None or max_uses < 0:
        max_uses = 1
    ok, reason = await repo.create_promocode(code, amount, max_uses)
    if not ok:
        msg = "⚠️ Bunday promokod allaqachon mavjud. Boshqa kod yuboring." if reason == "exists" else "❌ Kod yaratib bo'lmadi."
        await message.answer(msg, reply_markup=_promo_cancel_kb())
        return
    # Muvaffaqiyat — endi rejimga qaytamiz (foydalanuvchi roliga emas)
    await state.set_state(AdminStates.mode)
    limit_txt = "cheksiz" if max_uses == 0 else f"{max_uses} marta"
    await message.answer(
        f"✅ <b>Promokod yaratildi!</b>\n\n"
        f"🎁 Kod: <code>{code.strip().upper()}</code>\n"
        f"💵 Summa: <b>{_fmt_money(amount)} so'm</b>\n"
        f"🔢 Limit: <b>{limit_txt}</b>",
        reply_markup=_promo_back_kb(),
    )


@router.callback_query(F.data == "adm:promo_list")
async def cb_promo_list(callback: CallbackQuery) -> None:
    promos = await repo.list_promocodes(limit=30)
    if not promos:
        await _safe_edit(callback, "🎁 <b>Promokodlar</b>\n\nHozircha promokod yo'q.", _promo_back_kb())
        await callback.answer()
        return
    lines = []
    for p in promos:
        status = "✅" if p["is_active"] else "🚫"
        limit_txt = "∞" if p["max_uses"] == 0 else str(p["max_uses"])
        lines.append(
            f"{status} <code>{p['code']}</code> · {_fmt_money(p['amount'])} so'm · "
            f"{p['used_count']}/{limit_txt}"
        )
    await _safe_edit(callback, "🎁 <b>Promokodlar ro'yxati</b>\n\n" + "\n".join(lines), _promo_back_kb())
    await callback.answer()


@router.callback_query(F.data == "adm:promo_del")
async def cb_promo_del(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.promo_del)
    await _safe_edit(callback, "🗑 O'chiriladigan promokodni yuboring:", _promo_cancel_kb())
    await callback.answer()


@router.message(AdminStates.promo_del)
async def on_promo_del(message: Message, state: FSMContext) -> None:
    code = (message.text or "").strip()
    ok = await repo.deactivate_promocode(code)
    if ok:
        await state.set_state(AdminStates.mode)
        await message.answer(f"🗑 Promokod <code>{code.upper()}</code> o'chirildi.", reply_markup=_promo_back_kb())
    else:
        # Holatni saqlaymiz — admin boshqa kod yuborishi mumkin
        await message.answer("❌ Bunday promokod topilmadi. Qaytadan yuboring.", reply_markup=_promo_cancel_kb())


def _promo_cancel_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="✖️ Bekor qilish", callback_data="adm:promo"))
    return kb.as_markup()


def _promo_back_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="⬅️ Promokodlar", callback_data="adm:promo"))
    return kb.as_markup()


# ──────────────────────────── Admin rejimi: catch-all ────────────────────────────
# Admin rejimida (AdminStates.mode) yuborilgan har qanday matn/media TTS ga tushmasligi
# uchun shu yerda ushlanadi. Bu handler eng oxirida turadi — input-kutuvchi holatlar
# (broadcast, ban, balans...) o'z handlerlari bilan oldinroq ushlanadi.

@router.message(AdminStates.mode)
async def admin_mode_catch_all(message: Message) -> None:
    """Admin rejimida tasodifiy yuborilgan xabar — panelга yo'naltiramiz."""
    await message.answer(
        "🛠 Siz admin rejimidasiz. Amal tanlash uchun tugmalardan foydalaning.\n\n"
        "Oddiy foydalanuvchi rejimiga qaytish: <code>/admin quit</code>",
        reply_markup=panel_kb(),
    )


# ──────────────────────────── Yordamchilar ────────────────────────────

def _parse_int(raw: str | None) -> int | None:
    if not raw:
        return None
    raw = raw.strip()
    try:
        return int(raw)
    except ValueError:
        return None


async def _resolve_user(raw: str | None) -> dict | None:
    """Kirishni (ID raqam yoki @username) foydalanuvchi yozuviga aylantiradi."""
    if not raw:
        return None
    raw = raw.strip()
    uid = _parse_int(raw)
    if uid is not None:
        return await repo.find_user(uid)
    # Raqam emas — username deb qaraymiz
    return await repo.find_user_by_username(raw)


async def _safe_edit(
    callback: CallbackQuery, text: str, markup: InlineKeyboardMarkup | None
) -> None:
    """Xabarni xavfsiz tahrirlaydi (o'zgarmagan bo'lsa xato bermaydi)."""
    try:
        await callback.message.edit_text(text, reply_markup=markup)
    except Exception:  # noqa: BLE001
        # Masalan, "message is not modified" — e'tiborsiz qoldiramiz
        try:
            await callback.message.answer(text, reply_markup=markup)
        except Exception:  # noqa: BLE001
            pass
