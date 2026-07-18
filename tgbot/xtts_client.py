"""XTTS mikroservisi bilan ishlash uchun HTTP klient.

Bot (Python 3.13) ovoz klonlash xizmatiga (Python 3.11, alohida jarayon)
shu klient orqali murojaat qiladi.
"""
from __future__ import annotations

import logging
from pathlib import Path

import httpx

from .config import settings

logger = logging.getLogger(__name__)


class XTTSUnavailable(Exception):
    """Klonlash xizmati ishlamayotganda ko'tariladi."""


class EnrollError(Exception):
    """Ovoz namunasi qabul qilinmaganda (masalan, juda qisqa/sifatsiz)."""


async def is_available() -> bool:
    """Xizmat ishlab turibdimi (health check)."""
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            r = await client.get(f"{settings.xtts_url}/health")
            return r.status_code == 200
    except (httpx.HTTPError, OSError):
        return False


async def has_voice(user_id: int) -> bool:
    """Foydalanuvchining saqlangan ovoz namunasi bormi."""
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.get(f"{settings.xtts_url}/has-voice/{user_id}")
            r.raise_for_status()
            return bool(r.json().get("enrolled"))
    except (httpx.HTTPError, OSError) as e:
        raise XTTSUnavailable(str(e)) from e


async def enroll(
    user_id: int, audio_bytes: bytes, filename: str, append: bool = False
) -> dict:
    """Foydalanuvchi ovoz namunasini xizmatga yuboradi.

    append=False — yangi ovoz (eski namunalar o'chiriladi).
    append=True  — mavjud ovozga qo'shimcha namuna (sifatni oshiradi).
    Qaytaradi: xizmat javobi (samples soni, davomiylik).
    """
    try:
        async with httpx.AsyncClient(timeout=120) as client:
            r = await client.post(
                f"{settings.xtts_url}/enroll",
                data={"user_id": str(user_id), "append": str(append).lower()},
                files={"sample": (filename, audio_bytes, "application/octet-stream")},
            )
            r.raise_for_status()
            return r.json()
    except httpx.HTTPStatusError as e:
        # Xizmat 4xx/5xx qaytardi — sabab matnini ko'taramiz
        detail = ""
        try:
            detail = e.response.json().get("detail", "")
        except Exception:  # noqa: BLE001
            detail = e.response.text
        raise EnrollError(detail or str(e)) from e
    except (httpx.HTTPError, OSError) as e:
        raise XTTSUnavailable(str(e)) from e


async def clone(user_id: int, text: str, out_path: Path) -> Path:
    """Klonlangan ovoz bilan matnni o'qiydi, natijani out_path ga yozadi."""
    try:
        async with httpx.AsyncClient(timeout=settings.xtts_timeout) as client:
            r = await client.post(
                f"{settings.xtts_url}/clone",
                data={"user_id": str(user_id), "text": text, "lang": settings.xtts_lang},
            )
            r.raise_for_status()
            out_path.write_bytes(r.content)
            return out_path
    except (httpx.HTTPError, OSError) as e:
        raise XTTSUnavailable(str(e)) from e


async def delete_voice(user_id: int) -> None:
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            await client.delete(f"{settings.xtts_url}/voice/{user_id}")
    except (httpx.HTTPError, OSError):
        pass
