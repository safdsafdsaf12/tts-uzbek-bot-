import asyncio
import os
from datetime import datetime

from sqlalchemy import select

from tts_core.audio_service import synthesize
from tts_core.config import settings
from tts_core.db import SessionLocal
from tts_core.models import TTSFile, TTSJob


def process_job(job_id: str) -> None:
    asyncio.run(_process_job(job_id))


async def _process_job(job_id: str) -> None:
    async with SessionLocal() as session:
        job = await session.get(TTSJob, job_id)
        if job is None:
            return
        job.status = "processing"
        job.error = None
        await session.commit()

        try:
            outputs = await synthesize(
                text=job.input_text,
                user_id=job.user_id,
                job_id=job.id,
                created_at=job.created_at,
                voice=job.voice,
                speed=job.speed,
                pitch=job.pitch,
                audio_dir=settings.audio_dir,
            )

            for fmt, path in outputs.items():
                size = 0
                try:
                    size = os.path.getsize(path)
                except OSError:
                    pass
                session.add(TTSFile(job_id=job.id, format=fmt, path=path, size_bytes=size))

            job.status = "done"
            job.completed_at = datetime.utcnow()
            await session.commit()
        except Exception as e:
            job.status = "failed"
            job.error = str(e)
            await session.commit()


async def delete_job_files(job_id: str) -> list[str]:
    async with SessionLocal() as session:
        res = await session.execute(select(TTSFile.path).where(TTSFile.job_id == job_id))
        return [row[0] for row in res.all()]
