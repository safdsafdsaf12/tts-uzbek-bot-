import os
from io import BytesIO

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.queueing import get_queue
from api.schemas import (
    HistoryItem,
    HistoryResponse,
    SettingsResponse,
    SettingsUpdateRequest,
    TTSCreateRequest,
    TTSCreateResponse,
    TTSStatusResponse,
)
from tts_core.db import get_session
from tts_core.models import TTSFile, TTSJob
from tts_core.repo import create_job, get_or_create_settings, list_recent_jobs, update_settings


router = APIRouter()


@router.post("/tts", response_model=TTSCreateResponse)
async def create_tts(req: TTSCreateRequest, session: AsyncSession = Depends(get_session)) -> TTSCreateResponse:
    s = await get_or_create_settings(session, req.user_id)
    voice = req.voice or s.voice
    speed = req.speed if req.speed is not None else s.speed
    pitch = req.pitch if req.pitch is not None else s.pitch
    job = await create_job(
        session=session,
        user_id=req.user_id,
        source_type="text",
        input_text=req.text,
        input_filename=None,
        voice=voice,
        speed=speed,
        pitch=pitch,
    )
    q = get_queue()
    q.enqueue("worker.tasks.process_job", job.id)
    return TTSCreateResponse(job_id=job.id)


def _extract_text(filename: str, data: bytes) -> str:
    ext = os.path.splitext(filename.lower())[1]
    if ext == ".txt":
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            return data.decode("utf-8", errors="ignore")
    if ext == ".pdf":
        reader = PdfReader(BytesIO(data))
        parts: list[str] = []
        for page in reader.pages:
            t = page.extract_text() or ""
            parts.append(t)
        return "\n".join(parts).strip()
    raise HTTPException(status_code=400, detail="unsupported_file_type")


@router.post("/tts/file", response_model=TTSCreateResponse)
async def create_tts_from_file(
    user_id: int = Form(...),
    file: UploadFile = File(...),
    voice: str | None = Form(None),
    speed: float | None = Form(None),
    pitch: float | None = Form(None),
    session: AsyncSession = Depends(get_session),
) -> TTSCreateResponse:
    raw = await file.read()
    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="file_too_large")
    filename = file.filename or "upload"
    text = _extract_text(filename=filename, data=raw)
    if not text:
        raise HTTPException(status_code=400, detail="empty_text")
    if len(text) > 2000:
        text = text[:2000]
    s = await get_or_create_settings(session, user_id)
    job = await create_job(
        session=session,
        user_id=user_id,
        source_type="file",
        input_text=text,
        input_filename=filename,
        voice=voice or s.voice,
        speed=speed if speed is not None else s.speed,
        pitch=pitch if pitch is not None else s.pitch,
    )
    q = get_queue()
    q.enqueue("worker.tasks.process_job", job.id)
    return TTSCreateResponse(job_id=job.id)


@router.get("/tts/{job_id}", response_model=TTSStatusResponse)
async def get_tts_status(job_id: str, session: AsyncSession = Depends(get_session)) -> TTSStatusResponse:
    job = await session.get(TTSJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job_not_found")
    res = await session.execute(select(TTSFile).where(TTSFile.job_id == job_id))
    files = {f.format: f.id for f in res.scalars().all()}
    return TTSStatusResponse(job_id=job.id, status=job.status, error=job.error, files=files)


@router.get("/download/{file_id}")
async def download_file(file_id: str, session: AsyncSession = Depends(get_session)):
    f = await session.get(TTSFile, file_id)
    if f is None:
        raise HTTPException(status_code=404, detail="file_not_found")
    if not os.path.exists(f.path):
        raise HTTPException(status_code=404, detail="file_missing")
    media_type = "audio/mpeg" if f.format == "mp3" else "audio/ogg"
    filename = os.path.basename(f.path)
    return FileResponse(f.path, media_type=media_type, filename=filename)


@router.get("/users/{user_id}/settings", response_model=SettingsResponse)
async def get_settings(user_id: int, session: AsyncSession = Depends(get_session)) -> SettingsResponse:
    s = await get_or_create_settings(session, user_id)
    return SettingsResponse(user_id=s.user_id, voice=s.voice, speed=s.speed, pitch=s.pitch)


@router.patch("/users/{user_id}/settings", response_model=SettingsResponse)
async def patch_settings(
    user_id: int, req: SettingsUpdateRequest, session: AsyncSession = Depends(get_session)
) -> SettingsResponse:
    s = await update_settings(session, user_id, req.voice, req.speed, req.pitch)
    return SettingsResponse(user_id=s.user_id, voice=s.voice, speed=s.speed, pitch=s.pitch)


@router.get("/users/{user_id}/history", response_model=HistoryResponse)
async def history(user_id: int, session: AsyncSession = Depends(get_session)) -> HistoryResponse:
    jobs = await list_recent_jobs(session, user_id=user_id, limit=10)
    job_ids = [j.id for j in jobs]
    files_map: dict[str, dict[str, str]] = {}
    if job_ids:
        res = await session.execute(select(TTSFile).where(TTSFile.job_id.in_(job_ids)))
        for f in res.scalars().all():
            files_map.setdefault(f.job_id, {})[f.format] = f.id
    items = [
        HistoryItem(job_id=j.id, status=j.status, created_at=j.created_at.isoformat(), files=files_map.get(j.id, {}))
        for j in jobs
    ]
    return HistoryResponse(items=items)


@router.get("/health")
async def health():
    return {"ok": True}
