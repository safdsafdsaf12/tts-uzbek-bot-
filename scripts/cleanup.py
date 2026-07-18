import asyncio
import os

from tts_core.config import settings
from tts_core.repo import cleanup_old_jobs
from tts_core.db import SessionLocal


async def run() -> None:
    async with SessionLocal() as session:
        paths = await cleanup_old_jobs(session=session, retention_days=settings.retention_days)
    for p in paths:
        try:
            os.remove(p)
        except FileNotFoundError:
            pass


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
