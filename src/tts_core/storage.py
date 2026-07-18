import os
from datetime import datetime


def ensure_dir(path: str) -> None:
    os.makedirs(path, exist_ok=True)


def build_job_dir(audio_dir: str, user_id: int, created_at: datetime) -> str:
    date_part = created_at.strftime("%Y%m%d")
    return os.path.join(audio_dir, str(user_id), date_part)


def build_output_paths(audio_dir: str, user_id: int, created_at: datetime, job_id: str) -> dict[str, str]:
    job_dir = build_job_dir(audio_dir, user_id, created_at)
    ensure_dir(job_dir)
    return {
        "src": os.path.join(job_dir, f"{job_id}.src.mp3"),
        "mp3": os.path.join(job_dir, f"{job_id}.mp3"),
        "ogg": os.path.join(job_dir, f"{job_id}.ogg"),
    }
