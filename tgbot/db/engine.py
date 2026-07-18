"""Ma'lumotlar bazasi engine va sessiya boshqaruvi."""
from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from ..config import settings
from .models import Base

logger = logging.getLogger(__name__)


def _build_url() -> str:
    """DATABASE_URL .env da bo'lsa o'shani, aks holda lokal SQLite faylni ishlatadi."""
    url = settings.database_url
    if url:
        return url
    db_path = settings.data_dir / "bot.db"
    return f"sqlite+aiosqlite:///{db_path}"


DATABASE_URL = _build_url()

engine = create_async_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def init_db() -> None:
    """Jadvallarni yaratadi (agar mavjud bo'lmasa) va yengil migratsiyalarni qo'llaydi."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_apply_light_migrations)
    logger.info("Ma'lumotlar bazasi tayyor: %s", DATABASE_URL)


def _apply_light_migrations(sync_conn) -> None:
    """Mavjud jadvalga yangi ustunlar qo'shadi (SQLite uchun oddiy migration)."""
    from sqlalchemy import inspect, text

    inspector = inspect(sync_conn)
    try:
        columns = {col["name"] for col in inspector.get_columns("users")}
    except Exception:  # noqa: BLE001
        return

    # clone_mode ustuni qo'shilgan bo'lsa, eski DB ga ham qo'shamiz
    if "clone_mode" not in columns:
        try:
            sync_conn.execute(text("ALTER TABLE users ADD COLUMN clone_mode BOOLEAN DEFAULT 0"))
            logger.info("Migration: 'clone_mode' ustuni qo'shildi.")
        except Exception as e:  # noqa: BLE001
            logger.warning("clone_mode migration xatosi: %s", e)

    # is_banned ustuni (moderatsiya) eski DB ga qo'shiladi
    if "is_banned" not in columns:
        try:
            sync_conn.execute(text("ALTER TABLE users ADD COLUMN is_banned BOOLEAN DEFAULT 0"))
            logger.info("Migration: 'is_banned' ustuni qo'shildi.")
        except Exception as e:  # noqa: BLE001
            logger.warning("is_banned migration xatosi: %s", e)

    # balance ustuni (admin boshqaruvidagi hisob) eski DB ga qo'shiladi
    if "balance" not in columns:
        try:
            sync_conn.execute(text("ALTER TABLE users ADD COLUMN balance INTEGER DEFAULT 0"))
            logger.info("Migration: 'balance' ustuni qo'shildi.")
        except Exception as e:  # noqa: BLE001
            logger.warning("balance migration xatosi: %s", e)


@asynccontextmanager
async def get_session() -> AsyncIterator[AsyncSession]:
    """Sessiya kontekst-menejeri."""
    async with SessionLocal() as session:
        yield session
