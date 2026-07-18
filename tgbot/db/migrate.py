"""Eski JSON sozlamalarini SQLite/Postgres ga bir martalik ko'chirish."""
from __future__ import annotations

import json
import logging

from ..config import settings
from .engine import get_session
from .models import User

logger = logging.getLogger(__name__)


async def migrate_json_if_needed() -> None:
    """data/user_settings.json mavjud bo'lsa, uni DB ga ko'chiradi va arxivlaydi."""
    src = settings.settings_file
    if not src.exists():
        return

    try:
        with open(src, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        logger.warning("JSON migration o'qishda xatolik: %s", e)
        return

    if not isinstance(data, dict) or not data:
        src.rename(src.with_suffix(".json.migrated"))
        return

    # Statistikani ham o'qiymiz (agar bor bo'lsa)
    stats_users: dict = {}
    if settings.stats_file.exists():
        try:
            with open(settings.stats_file, "r", encoding="utf-8") as f:
                stats_users = json.load(f).get("users", {})
        except (json.JSONDecodeError, OSError):
            pass

    migrated = 0
    async with get_session() as session:
        for uid_str, prefs in data.items():
            try:
                uid = int(uid_str)
            except (TypeError, ValueError):
                continue
            if await session.get(User, uid) is not None:
                continue
            ustats = stats_users.get(uid_str, {})
            session.add(User(
                user_id=uid,
                voice=prefs.get("voice", settings.default_voice),
                speed=prefs.get("speed", settings.default_speed),
                effect=prefs.get("effect", settings.default_effect),
                requests=int(ustats.get("requests", 0)),
                chars=int(ustats.get("chars", 0)),
            ))
            migrated += 1
        if migrated:
            await session.commit()

    # JSON fayllarni arxivlaymiz (qayta ko'chirilmasligi uchun)
    src.rename(src.with_suffix(".json.migrated"))
    if settings.stats_file.exists():
        settings.stats_file.rename(settings.stats_file.with_suffix(".json.migrated"))

    logger.info("JSON dan %d foydalanuvchi DB ga ko'chirildi.", migrated)
