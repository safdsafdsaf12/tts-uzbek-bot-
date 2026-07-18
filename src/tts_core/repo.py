from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from tts_core.models import TTSFile, TTSJob, UserSettings


async def get_or_create_settings(session: AsyncSession, user_id: int) -> UserSettings:
    obj = await session.get(UserSettings, user_id)
    if obj is not None:
        return obj
    obj = UserSettings(user_id=user_id)
    session.add(obj)
    await session.commit()
    await session.refresh(obj)
    return obj


async def update_settings(
    session: AsyncSession, user_id: int, voice: str | None, speed: float | None, pitch: float | None
) -> UserSettings:
    obj = await get_or_create_settings(session, user_id)
    if voice is not None:
        obj.voice = voice
    if speed is not None:
        obj.speed = speed
    if pitch is not None:
        obj.pitch = pitch
    obj.updated_at = datetime.utcnow()
    await session.commit()
    await session.refresh(obj)
    return obj


async def create_job(
    session: AsyncSession,
    user_id: int,
    source_type: str,
    input_text: str,
    input_filename: str | None,
    voice: str,
    speed: float,
    pitch: float,
) -> TTSJob:
    job = TTSJob(
        user_id=user_id,
        source_type=source_type,
        input_text=input_text,
        input_filename=input_filename,
        voice=voice,
        speed=speed,
        pitch=pitch,
        status="queued",
    )
    session.add(job)
    await session.commit()
    await session.refresh(job)
    return job


async def list_recent_jobs(session: AsyncSession, user_id: int, limit: int = 10) -> list[TTSJob]:
    res = await session.execute(
        select(TTSJob).where(TTSJob.user_id == user_id).order_by(TTSJob.created_at.desc()).limit(limit)
    )
    return list(res.scalars().all())


async def cleanup_old_jobs(session: AsyncSession, retention_days: int) -> list[str]:
    cutoff = datetime.utcnow() - timedelta(days=retention_days)
    res = await session.execute(select(TTSFile.path).join(TTSJob).where(TTSJob.created_at < cutoff))
    paths = [row[0] for row in res.all()]
    await session.execute(delete(TTSFile).where(TTSFile.path.in_(paths)))
    await session.execute(delete(TTSJob).where(TTSJob.created_at < cutoff))
    await session.commit()
    return paths
