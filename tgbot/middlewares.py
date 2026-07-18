"""Middleware'lar: rate limiting (spam himoyasi) va ban tekshiruvi."""
from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from .config import settings
from .db import repo


class BanMiddleware(BaseMiddleware):
    """Bloklangan foydalanuvchilarning so'rovlarini to'sib qo'yadi (adminlar bundan mustasno)."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = getattr(event, "from_user", None)
        if user is not None and not settings.is_admin(user.id):
            if await repo.is_banned(user.id):
                # Bloklangan: jim turamiz (matnli xabarga qisqa eslatma)
                if isinstance(event, Message):
                    try:
                        await event.answer("🚫 Siz botdan foydalanish huquqidan mahrumsiz.")
                    except Exception:  # noqa: BLE001
                        pass
                elif isinstance(event, CallbackQuery):
                    try:
                        await event.answer("🚫 Bloklangansiz.", show_alert=True)
                    except Exception:  # noqa: BLE001
                        pass
                return None
        return await handler(event, data)


class ThrottlingMiddleware(BaseMiddleware):
    """Har bir foydalanuvchi uchun so'rovlar tezligini cheklaydi."""

    def __init__(self, rate: float | None = None) -> None:
        self.rate = rate if rate is not None else settings.rate_limit_seconds
        self._last_call: dict[int, float] = {}

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        # Faqat matnli xabarlarni (buyruq bo'lmaganlarni) cheklaymiz
        if isinstance(event, Message) and event.text and not event.text.startswith("/"):
            user = event.from_user
            if user is not None:
                now = time.monotonic()
                last = self._last_call.get(user.id, 0.0)
                if now - last < self.rate:
                    # Juda tez-tez yuborilgan — bloklaymiz
                    data["throttled"] = True
                else:
                    self._last_call[user.id] = now
                    data["throttled"] = False
        return await handler(event, data)
