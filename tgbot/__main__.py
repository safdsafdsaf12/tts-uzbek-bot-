"""Bot kirish nuqtasi (entry point).

Ishga tushirish:  python -m tgbot
"""
from __future__ import annotations

import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, BotCommandScopeChat

from . import admin, audio
from .config import settings
from .db import init_db
from .db.migrate import migrate_json_if_needed
from .handlers import router
from .middlewares import BanMiddleware, ThrottlingMiddleware

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("tgbot")

# Vaqtinchalik tarmoq uzilishlarida (Telegram serveriga ulanish) log shovqinini
# kamaytiramiz — bular avtomatik qayta ulanadi, ERROR darajasi shart emas.
logging.getLogger("aiogram.dispatcher").setLevel(logging.CRITICAL)


async def set_commands(bot: Bot) -> None:
    """Telegram '/' menyusidagi buyruqlarni o'rnatadi."""
    commands = [
        BotCommand(command="start", description="🚀 Botni ishga tushirish"),
        BotCommand(command="menu", description="⚙️ Sozlamalar menyusi"),
        BotCommand(command="settings", description="📋 Joriy sozlamalar"),
        BotCommand(command="balance", description="💰 Balansim"),
        BotCommand(command="promo", description="🎁 Promokod kiritish"),
        BotCommand(command="clone", description="🎭 Ovoz klonlash"),
        BotCommand(command="help", description="📖 Yordam"),
    ]
    await bot.set_my_commands(commands)

    # Adminlar uchun qo'shimcha '/admin' buyrug'i (faqat ularning chatida ko'rinadi)
    admin_commands = commands + [
        BotCommand(command="admin", description="🛠 Admin panel"),
    ]
    for admin_id in settings.admin_ids:
        try:
            await bot.set_my_commands(
                admin_commands, scope=BotCommandScopeChat(chat_id=admin_id)
            )
        except Exception as e:  # noqa: BLE001
            logger.warning("Admin buyruqlarini o'rnatishda xato (id=%s): %s", admin_id, e)


async def main() -> None:
    if not settings.token:
        logger.error("TELEGRAM_BOT_TOKEN .env faylida topilmadi!")
        sys.exit(1)

    # Ma'lumotlar bazasini tayyorlash va eski JSON ma'lumotlarini ko'chirish
    await init_db()
    await migrate_json_if_needed()

    # Eski yetim vaqtinchalik fayllarni tozalash (oldingi qulashlardan qolgan)
    audio.cleanup_temp_dir()

    bot = Bot(
        token=settings.token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())

    # Middleware (tartib muhim: avval ban tekshiruvi, keyin throttling)
    dp.message.middleware(BanMiddleware())
    dp.callback_query.middleware(BanMiddleware())
    dp.message.middleware(ThrottlingMiddleware())

    # Router'lar (admin birinchi — admin buyruqlari ustun bo'lishi uchun)
    dp.include_router(admin.router)
    dp.include_router(router)

    # Buyruqlar menyusi
    await set_commands(bot)

    me = await bot.get_me()
    logger.info("Bot ishga tushdi: @%s", me.username)
    logger.info("Adminlar: %s", ", ".join(map(str, settings.admin_ids)) or "yo'q ⚠️")
    logger.info("Effektlar: %s", "yoqilgan ✅" if audio.effects_available() else "o'chiq (FFmpeg yo'q) ⚠️")

    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Bot to'xtatildi.")
