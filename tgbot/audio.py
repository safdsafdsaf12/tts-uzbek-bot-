"""TTS generatsiya va audio effektlar (FFmpeg orqali)."""
from __future__ import annotations

import asyncio
import logging
import uuid
from pathlib import Path

import edge_tts

from .config import EFFECTS, SPEEDS, VOICES, settings

logger = logging.getLogger(__name__)


def _get_ffmpeg_exe() -> str | None:
    """Bundled FFmpeg yo'lini qaytaradi (imageio-ffmpeg orqali)."""
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as e:  # noqa: BLE001
        logger.warning("FFmpeg topilmadi: %s", e)
        return None


FFMPEG_EXE = _get_ffmpeg_exe()


def speed_to_rate(speed_key: str) -> str:
    """Tezlik kalitini Edge TTS rate formatiga aylantiradi (+30% / -30%)."""
    speed = SPEEDS.get(speed_key, SPEEDS[settings.default_speed]).value
    percent = int(round((speed - 1.0) * 100))
    return f"+{percent}%" if percent >= 0 else f"{percent}%"


# FFmpeg audio filtrlari (har bir effekt uchun)
_EFFECT_FILTERS: dict[str, str] = {
    # Klassik robot ovozi: FFT orqali ovoz monotonlashtiriladi (metall, robotsimon)
    "robot": (
        "afftfilt=real='hypot(re,im)*sin(0)':imag='hypot(re,im)*cos(0)':"
        "win_size=512:overlap=0.75,aecho=0.8:0.8:5:0.5"
    ),
    "chipmunk": "asetrate=24000*1.45,aresample=24000,atempo=0.7",
    "deep": "asetrate=24000*0.82,aresample=24000,atempo=1.22",
    "demon": "asetrate=24000*0.7,aresample=24000,aecho=0.8:0.8:50:0.5",
    "echo": "aecho=0.8:0.88:60:0.4",
    "cave": "aecho=0.8:0.9:1000:0.6",
    "stadium": "aecho=0.8:0.9:500|700|900:0.5|0.4|0.3",
    "bass": "bass=g=12:f=110:w=0.4",
    "phone": "highpass=f=400,lowpass=f=3400,acompressor",
    "radio": "highpass=f=500,lowpass=f=3000,acrusher=bits=8:mode=log",
    "underwater": "lowpass=f=600,aecho=0.8:0.7:20:0.5",
    "tremolo": "tremolo=f=6:d=0.7",
    "vibrato": "vibrato=f=7:d=0.5,alimiter=limit=0.9",
    "drunk": "vibrato=f=3:d=0.8,tremolo=f=2:d=0.5,alimiter=limit=0.9",
    "space": "aecho=0.8:0.88:120:0.5,flanger",
    "eightd": "apulsator=hz=0.4",
    "chorus": "chorus=0.7:0.9:55:0.4:0.25:2",
}


async def _tts_save(text: str, voice: str, rate: str, out_path: Path, retries: int = 3) -> None:
    """Edge TTS generatsiya, vaqtinchalik xatoliklarda qayta urinish bilan."""
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            communicate = edge_tts.Communicate(text, voice, rate=rate)
            await communicate.save(str(out_path))
            # Fayl bo'sh emasligini tekshiramiz
            if out_path.exists() and out_path.stat().st_size > 0:
                return
            raise edge_tts.exceptions.NoAudioReceived("Bo'sh audio fayl")
        except Exception as e:  # noqa: BLE001
            last_error = e
            logger.warning("TTS urinish %d/%d muvaffaqiyatsiz: %s", attempt, retries, e)
            out_path.unlink(missing_ok=True)
            if attempt < retries:
                await asyncio.sleep(0.8 * attempt)
    # Hamma urinishlar muvaffaqiyatsiz
    raise last_error if last_error else RuntimeError("TTS muvaffaqiyatsiz")


async def synthesize(text: str, voice_key: str, speed_key: str, effect_key: str) -> Path:
    """Matnni ovozga aylantiradi va (kerak bo'lsa) effekt qo'llaydi.

    Returns: yaratilgan MP3 fayl yo'li.
    """
    voice = VOICES.get(voice_key, VOICES[settings.default_voice]).code
    rate = speed_to_rate(speed_key)

    uid = uuid.uuid4().hex
    raw_path = settings.temp_dir / f"{uid}_raw.mp3"

    # Edge TTS generatsiya (retry bilan)
    await _tts_save(text, voice, rate, raw_path)

    # Effekt yo'q yoki FFmpeg yo'q bo'lsa, raw faylni qaytaramiz
    if effect_key == "none" or effect_key not in _EFFECT_FILTERS or not FFMPEG_EXE:
        return raw_path

    out_path = settings.temp_dir / f"{uid}_fx.mp3"
    filter_str = _EFFECT_FILTERS[effect_key]

    cmd = [
        FFMPEG_EXE, "-hide_banner", "-loglevel", "error",
        "-i", str(raw_path), "-af", filter_str, "-y", str(out_path),
    ]

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await proc.communicate()
        if proc.returncode == 0 and out_path.exists():
            raw_path.unlink(missing_ok=True)
            return out_path
        logger.error("FFmpeg xatolik (%s): %s", effect_key, stderr.decode(errors="ignore"))
    except Exception as e:  # noqa: BLE001
        logger.error("Effekt qo'llashda xatolik: %s", e)

    # Xato bo'lsa, raw faylni qaytaramiz
    out_path.unlink(missing_ok=True)
    return raw_path


def cleanup(path: Path) -> None:
    """Vaqtinchalik faylni o'chiradi."""
    try:
        path.unlink(missing_ok=True)
    except OSError as e:
        logger.warning("Faylni o'chirishda xatolik (%s): %s", path, e)


def cleanup_temp_dir(max_age_seconds: int = 3600) -> int:
    """temp papkadagi eski yetim fayllarni o'chiradi (bot qulаganда qolganlar).

    max_age_seconds dan eski fayllar o'chiriladi. O'chirilgan fayllar sonini qaytaradi.
    """
    import time

    removed = 0
    now = time.time()
    try:
        for f in settings.temp_dir.glob("*"):
            if not f.is_file():
                continue
            try:
                if now - f.stat().st_mtime > max_age_seconds:
                    f.unlink(missing_ok=True)
                    removed += 1
            except OSError:
                continue
    except Exception as e:  # noqa: BLE001
        logger.warning("temp tozalashda xato: %s", e)
    if removed:
        logger.info("temp papkadan %d ta eski fayl o'chirildi.", removed)
    return removed


async def to_wav_mono(src_bytes: bytes, src_suffix: str = ".ogg") -> bytes:
    """Istalgan audio (MP3/OGG/...) ni mono 22050 Hz WAV baytlariga aylantiradi.

    XTTS klonlash uchun namuna shu formatда bo'lishi kerak. FFmpeg.exe (bundled)
    orqali ishlaydi — XTTS xizmatida alohida FFmpeg shart bo'lmaydi.
    """
    if not FFMPEG_EXE:
        raise RuntimeError("FFmpeg topilmadi — audio konvertatsiya imkonsiz.")

    uid = uuid.uuid4().hex
    in_path = settings.temp_dir / f"{uid}_in{src_suffix}"
    out_path = settings.temp_dir / f"{uid}_conv.wav"
    in_path.write_bytes(src_bytes)

    cmd = [
        FFMPEG_EXE, "-hide_banner", "-loglevel", "error",
        "-i", str(in_path),
        "-ac", "1", "-ar", "22050",      # mono, 22.05 kHz
        "-c:a", "pcm_s16le",             # standart WAV (16-bit PCM)
        "-y", str(out_path),
    ]
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await proc.communicate()
        if proc.returncode != 0 or not out_path.exists():
            raise RuntimeError(f"FFmpeg konvertatsiya xatosi: {stderr.decode(errors='ignore')}")
        return out_path.read_bytes()
    finally:
        in_path.unlink(missing_ok=True)
        out_path.unlink(missing_ok=True)


def effects_available() -> bool:
    """Effektlar ishlay oladimi (FFmpeg bormi)."""
    return FFMPEG_EXE is not None


async def to_voice_ogg(src_path: Path) -> Path:
    """Audioni Telegram voice xabari uchun OGG/Opus ga kodlaydi.

    Telegram voice xabarlari OGG (Opus) kodeki bo'lishi SHART. WAV ni '.ogg'
    deb belgilab yuborish shovqin/buzilishga olib keladi. Bu funksiya audioni
    to'g'ri Opus formatига aylantiradi (48 kHz, voice uchun moslangan).

    Returns: yaratilgan .ogg fayl yo'li (FFmpeg bo'lmasa — manba faylni qaytaradi).
    """
    if not FFMPEG_EXE:
        return src_path

    out_path = src_path.with_name(f"{src_path.stem}_voice.ogg")
    cmd = [
        FFMPEG_EXE, "-hide_banner", "-loglevel", "error",
        "-i", str(src_path),
        "-ac", "1", "-ar", "48000",          # mono, 48 kHz (Opus uchun maqbul)
        "-c:a", "libopus",
        "-b:a", "96k",                        # yuqoriroq bitreyt — tiniq, tabiiy ovoz
        "-application", "audio",              # tabiiy tembr uchun (voip emas — u ingichkalashtiradi)
        "-vbr", "on",
        "-compression_level", "10",           # eng yuqori sifatli kodlash
        "-y", str(out_path),
    ]
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await proc.communicate()
        if proc.returncode != 0 or not out_path.exists():
            logger.error("OGG/Opus kodlash xatosi: %s", stderr.decode(errors="ignore"))
            return src_path
        return out_path
    except Exception as e:  # noqa: BLE001
        logger.error("to_voice_ogg xatosi: %s", e)
        return src_path
