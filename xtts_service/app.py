"""XTTS-v2 ovoz klonlash mikroservisi (professional sifat).

Bu xizmat ALOHIDA Python 3.11 muhitida (.venv-xtts) ishlaydi,
chunki coqui-tts Python 3.13 ni qo'llab-quvvatlamaydi.

Ishga tushirish:
    .venv-xtts\\Scripts\\python.exe -m uvicorn xtts_service.app:app --host 127.0.0.1 --port 8100

Sifat uchun qo'llanilgan usullar:
  • Referens audioni tozalash (sukunatni kesish, baland o'tkazgich filtr, normalizatsiya)
  • Bir nechta namunani birlashtirib kuchli speaker embedding olish
  • Speaker latentlarini enroll paytida hisoblab, diskka keshlash (tez va barqaror)
  • XTTS ning past darajadagi inference API si — sozlangan parametrlar bilan
  • Chiqish audiosini normalizatsiya qilish

Bot (Python 3.13) bu xizmatga HTTP orqali murojaat qiladi.
"""
from __future__ import annotations

import logging
import os
import uuid
from pathlib import Path

import torch
from fastapi import FastAPI, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
logger = logging.getLogger("xtts")


# ──────────── torchaudio -> soundfile yo'naltirish (FFmpeg DLL siz ishlash) ────────────
def _install_torchaudio_soundfile_shim() -> None:
    try:
        import numpy as np
        import soundfile as sf
        import torchaudio
    except Exception as e:  # noqa: BLE001
        logger.warning("torchaudio/soundfile shim o'rnatilmadi: %s", e)
        return

    def _sf_load(filepath, *args, **kwargs):
        data, sr = sf.read(str(filepath), dtype="float32", always_2d=True)
        tensor = torch.from_numpy(np.ascontiguousarray(data.T))
        return tensor, sr

    def _sf_save(filepath, src, sample_rate, *args, **kwargs):
        data = src.detach().cpu().numpy() if hasattr(src, "detach") else np.asarray(src)
        if data.ndim == 2:
            data = data.T
        sf.write(str(filepath), data, int(sample_rate))

    torchaudio.load = _sf_load
    torchaudio.save = _sf_save
    logger.info("torchaudio.load/save -> soundfile shim o'rnatildi (FFmpeg DLL kerak emas).")


_install_torchaudio_soundfile_shim()

# Coqui litsenziya (CPML) rozligini avtomatik tasdiqlaymiz.
os.environ.setdefault("COQUI_TOS_AGREED", "1")
os.environ.setdefault("TTS_HOME", str((Path(__file__).resolve().parent.parent / "data" / "models")))

# ──────────── Konfiguratsiya ────────────
MODEL_NAME = "tts_models/multilingual/multi-dataset/xtts_v2"
DEFAULT_LANG = os.getenv("XTTS_LANG", "tr")
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
VOICES_DIR = DATA_DIR / "voices"        # har bir user uchun: voices/<uid>/
OUT_DIR = DATA_DIR / "temp"
VOICES_DIR.mkdir(parents=True, exist_ok=True)
OUT_DIR.mkdir(parents=True, exist_ok=True)

REF_SR = 22050          # referens audio namuna chastotasi
OUT_SR = 24000          # XTTS chiqish chastotasi

# Inference sifat parametrlari (env orqali sozlanadi)
# Tabiiy, jonli ovoz uchun moslangan qiymatlar (Coqui XTTS-v2 tavsiyalari asosida):
TEMPERATURE = float(os.getenv("XTTS_TEMPERATURE", "0.70"))   # ifodalilik (0.65-0.75 = tabiiy muvozanat)
REPETITION_PENALTY = float(os.getenv("XTTS_REP_PENALTY", "2.5"))  # past=tabiiy oqim, baland=g'alati ohang
LENGTH_PENALTY = float(os.getenv("XTTS_LEN_PENALTY", "1.0"))
TOP_K = int(os.getenv("XTTS_TOP_K", "50"))
TOP_P = float(os.getenv("XTTS_TOP_P", "0.80"))               # 0.80 = tabiiy, kamroq tasodifiy
SPEED = float(os.getenv("XTTS_SPEED", "1.0"))                # nutq tezligi (1.0 = tabiiy)
# Referensdan qancha audio ishlatish (sekund) — ko'proq = barqarorroq, tabiiyroq tembr
GPT_COND_LEN = int(os.getenv("XTTS_GPT_COND_LEN", "40"))
MAX_REF_LEN = int(os.getenv("XTTS_MAX_REF_LEN", "90"))

app = FastAPI(title="XTTS Voice Cloning Service (Pro)")
_tts = None       # coqui TTS API obyekti (lazy-load)
_xtts = None      # past darajadagi Xtts modeli
_latent_cache: dict[int, tuple] = {}   # user_id -> (gpt_cond_latent, speaker_embedding)


def _device() -> str:
    return "cuda" if torch.cuda.is_available() else "cpu"


def _user_dir(user_id: int) -> Path:
    d = VOICES_DIR / str(user_id)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _sample_paths(user_id: int) -> list[Path]:
    d = VOICES_DIR / str(user_id)
    samples = sorted(d.glob("sample_*.wav")) if d.exists() else []
    if samples:
        return samples
    # Eski format: voices/<uid>.wav
    legacy = VOICES_DIR / f"{user_id}.wav"
    return [legacy] if legacy.exists() else []


def _latents_path(user_id: int) -> Path:
    return VOICES_DIR / str(user_id) / "latents.pt"


def _has_voice(user_id: int) -> bool:
    return bool(_sample_paths(user_id)) or _latents_path(user_id).exists() \
        or (VOICES_DIR / f"{user_id}.wav").exists()


def _get_model():
    """Modelni bir marta yuklaydi (xotirada saqlanadi)."""
    global _tts, _xtts
    if _tts is None:
        from TTS.api import TTS
        device = _device()
        logger.info("XTTS-v2 modeli yuklanmoqda (device=%s)...", device)
        _tts = TTS(MODEL_NAME).to(device)
        _xtts = _tts.synthesizer.tts_model
        logger.info("Model tayyor.")
    return _xtts


# ──────────── Audio yordamchilari ────────────

def _preprocess_reference(in_path: Path, out_path: Path) -> float:
    """Referens audioni professional darajada tozalaydi.

    Bosqichlar: yuklash -> shovqin kamaytirish -> baland o'tkazgich filtr ->
    sukunatni kesish -> normalizatsiya. Maqsad: toza, tiniq referens.

    Qaytaradi: tozalangandan keyingi davomiylik (sekund).
    """
    import librosa
    import numpy as np
    import soundfile as sf

    # Mono, REF_SR ga yuklash
    y, _ = librosa.load(str(in_path), sr=REF_SR, mono=True)
    if y.size == 0:
        raise ValueError("bo'sh audio")

    # 1) Baland o'tkazgich filtr — past chastotali gumburlash/shovqinni olib tashlaydi (~60 Hz)
    try:
        from scipy.signal import butter, sosfiltfilt
        sos = butter(4, 60, btype="highpass", fs=REF_SR, output="sos")
        y = sosfiltfilt(sos, y).astype(np.float32)
    except Exception:  # noqa: BLE001
        pass

    # 2) Spektral shovqin kamaytirish (fon shovqini, shisht, ventilyator va h.k.)
    try:
        import noisereduce as nr
        y = nr.reduce_noise(
            y=y, sr=REF_SR,
            stationary=False,       # o'zgaruvchan fon shovqini uchun
            prop_decrease=0.85,     # shovqinni 85% kamaytirish (ovozni saqlash uchun to'liq emas)
        ).astype(np.float32)
    except Exception as e:  # noqa: BLE001
        logger.warning("Shovqin kamaytirish o'tkazib yuborildi: %s", e)

    # 3) Boshi/oxiridagi sukunatni yumshoq kesish
    y, _ = librosa.effects.trim(y, top_db=35)

    # 4) RMS normalizatsiya (barqaror balandlik), so'ng peak cheklash (klipingsiz)
    rms = float(np.sqrt(np.mean(y ** 2))) if y.size else 0.0
    if rms > 1e-6:
        target_rms = 0.06           # ~ -24 dBFS, tabiiy nutq darajasi
        y = y * (target_rms / rms)
    peak = float(np.max(np.abs(y))) if y.size else 0.0
    if peak > 0.97:
        y = y * (0.97 / peak)
    y = y.astype(np.float32)

    sf.write(str(out_path), y, REF_SR, subtype="PCM_16")
    return float(len(y) / REF_SR)


def _split_text_simple(text: str, max_len: int = 200) -> list[str]:
    """Matnni jumlalarga bo'ladi (spacy siz). Uzun jumlalarni max_len bo'yicha kesadi."""
    import re

    # Jumla chegaralari bo'yicha bo'lish
    parts = re.split(r"(?<=[.!?…])\s+", text.strip())
    chunks: list[str] = []
    for p in parts:
        p = p.strip()
        if not p:
            continue
        if len(p) <= max_len:
            chunks.append(p)
        else:
            # Uzun jumla — vergul yoki probel bo'yicha bo'lamiz
            buf = ""
            for word in p.split():
                if len(buf) + len(word) + 1 > max_len:
                    if buf:
                        chunks.append(buf.strip())
                    buf = word
                else:
                    buf = f"{buf} {word}".strip()
            if buf:
                chunks.append(buf.strip())
    return chunks or [text.strip()]


def _infer_chunked(xtts, text, lang, gpt_cond_latent, speaker_embedding):
    """Text splitting (spacy) ishlamasa: matnni o'zimiz bo'lib, har bo'lakni klonlaymiz."""
    import numpy as np

    chunks = _split_text_simple(text)
    wavs = []
    for i, ch in enumerate(chunks):
        res = xtts.inference(
            text=ch,
            language=lang,
            gpt_cond_latent=gpt_cond_latent,
            speaker_embedding=speaker_embedding,
            temperature=TEMPERATURE,
            length_penalty=LENGTH_PENALTY,
            repetition_penalty=REPETITION_PENALTY,
            top_k=TOP_K,
            top_p=TOP_P,
            speed=SPEED,
            enable_text_splitting=False,
        )
        w = res["wav"] if isinstance(res, dict) else res
        seg = np.asarray(w, dtype=np.float32).reshape(-1)
        # Har segment chetidagi mayda chiqillashni yumshatamiz (crossfadega tayyorlash)
        edge = min(int(0.008 * OUT_SR), seg.size // 2)
        if edge > 0:
            ramp = np.linspace(0.0, 1.0, edge, dtype=np.float32)
            seg[:edge] *= ramp
            seg[-edge:] *= ramp[::-1]
        wavs.append(seg)
        # Bo'laklar orasiga tabiiy pauza (jumla oxiri uzunroq, qolgani qisqa)
        if i < len(chunks) - 1:
            gap = 0.18 if ch.endswith((".", "!", "?", "…")) else 0.10
            wavs.append(np.zeros(int(gap * OUT_SR), dtype=np.float32))
    return {"wav": np.concatenate(wavs) if wavs else np.zeros(1, dtype=np.float32)}


def _looks_degenerate(wav, text: str) -> bool:
    """XTTS natijasida tipik artefakt borligini taxminiy aniqlaydi.

    Belgilar: matnga nisbatan haddan tashqari uzun audio (takror/loop), yoki
    oxirida juda uzun sukunat (model "qotib qolgan"). Bu mukammal emas, lekin
    eng yomon holatlarni ushlaydi va qayta generatsiyaga turtki beradi.
    """
    import numpy as np

    a = np.asarray(wav, dtype=np.float32).reshape(-1)
    if a.size == 0:
        return True

    dur = a.size / OUT_SR
    n_chars = max(len(text), 1)
    chars_per_sec = n_chars / dur if dur > 0 else 999
    # Tipik nutq ~12-18 belgi/sekund. 4 dan past = shubhali cho'zilish/loop.
    if dur > 3.0 and chars_per_sec < 4.0:
        return True

    # Oxirgi 1.5s deyarli jim bo'lsa (model "osilib qolgan")
    tail = a[-int(1.5 * OUT_SR):] if a.size > int(1.5 * OUT_SR) else a
    if tail.size and float(np.sqrt(np.mean(tail ** 2))) < 0.002 and dur > 4.0:
        return True

    return False


def _normalize_output(wav, sr: int):
    """Chiqish audiosini TABIIY ovoz uchun yengil qayta ishlaydi.

    Falsafa: XTTS o'zi tabiiy ovoz beradi — ortiqcha DSP uni sun'iy qiladi.
    Shuning uchun faqat yengil tozalash: DC olib tashlash, past chastota filtri,
    yumshoq peak-limiter (saturatsiyasiz) va loudness normalizatsiya.
    """
    import numpy as np

    audio = np.asarray(wav, dtype=np.float32).reshape(-1)
    if audio.size == 0:
        return audio

    # 1) DC offset (markazdan siljish) ni olib tashlash
    audio = audio - float(np.mean(audio))

    # 2) Past chastotali gumburlash/shovqinni tozalash (~50 Hz highpass, yumshoq)
    try:
        from scipy.signal import butter, sosfiltfilt
        sos = butter(2, 50, btype="highpass", fs=sr, output="sos")
        audio = sosfiltfilt(sos, audio).astype(np.float32)
    except Exception:  # noqa: BLE001
        pass

    # 3) Yengil de-ess: 7 kHz dan yuqori achchiq sibilyantlarni ozgina yumshatamiz
    #    (faqat 15% — ovoz tabiiyligini saqlash uchun)
    try:
        from scipy.signal import butter, sosfiltfilt
        sos_high = butter(2, 7000, btype="highpass", fs=sr, output="sos")
        high = sosfiltfilt(sos_high, audio).astype(np.float32)
        audio = (audio - 0.15 * high).astype(np.float32)
    except Exception:  # noqa: BLE001
        pass

    # 4) Loudness normalizatsiya (RMS ~ -18 dBFS, tabiiy nutq darajasi)
    #    Saturatsiya/kompressiya YO'Q — ovozning tabiiy dinamikasi saqlanadi.
    rms = float(np.sqrt(np.mean(audio ** 2)))
    if rms > 1e-5:
        target_rms = 0.125
        gain = target_rms / rms
        # Gain ni cheklab qo'yamiz (juda jim audioni haddan tashqari kuchaytirmaslik uchun)
        gain = min(gain, 8.0)
        audio = (audio * gain).astype(np.float32)

    # 5) Yumshoq peak-limiter — faqat 0.97 dan oshган cho'qqilarni bosadi (klipingsiz)
    peak = float(np.max(np.abs(audio)))
    if peak > 0.97:
        audio = (audio * (0.97 / peak)).astype(np.float32)

    # 6) Boshi va oxiriga qisqa fade (chiqillashni oldini oladi)
    fade = min(int(0.012 * sr), audio.size // 2)
    if fade > 0:
        ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)
        audio[:fade] *= ramp
        audio[-fade:] *= ramp[::-1]
    return audio


def _compute_latents(user_id: int):
    """Foydalanuvchi namunalaridan speaker latentlarini hisoblaydi."""
    xtts = _get_model()
    paths = [str(p) for p in _sample_paths(user_id)]
    if not paths:
        # Eski format: voices/<uid>.wav
        legacy = VOICES_DIR / f"{user_id}.wav"
        if legacy.exists():
            paths = [str(legacy)]
    if not paths:
        raise FileNotFoundError("namuna yo'q")
    gpt_cond_latent, speaker_embedding = xtts.get_conditioning_latents(
        audio_path=paths,
        gpt_cond_len=GPT_COND_LEN,
        gpt_cond_chunk_len=6,
        max_ref_length=MAX_REF_LEN,
        sound_norm_refs=True,
        librosa_trim_db=None,
    )
    return gpt_cond_latent, speaker_embedding


def _save_latents(user_id: int, gpt_cond_latent, speaker_embedding) -> None:
    lp = _latents_path(user_id)
    lp.parent.mkdir(parents=True, exist_ok=True)
    torch.save(
        {"gpt": gpt_cond_latent.cpu(), "spk": speaker_embedding.cpu()},
        str(lp),
    )


def _load_latents(user_id: int):
    """Keshlangan latentlarni qaytaradi (xotira -> disk -> qayta hisoblash)."""
    if user_id in _latent_cache:
        return _latent_cache[user_id]
    lp = _latents_path(user_id)
    if lp.exists():
        try:
            data = torch.load(str(lp), map_location="cpu")
            result = (data["gpt"], data["spk"])
            _latent_cache[user_id] = result
            return result
        except Exception as e:  # noqa: BLE001
            logger.warning("Latent yuklashda xato, qayta hisoblanadi: %s", e)
    # Qayta hisoblash (eski format yoki kesh yo'q)
    result = _compute_latents(user_id)
    _save_latents(user_id, *result)
    _latent_cache[user_id] = result
    return result


# ──────────── Endpointlar ────────────

@app.get("/health")
def health() -> dict:
    return {"status": "ok", "device": _device(), "model_loaded": _tts is not None}


@app.post("/enroll")
async def enroll(
    user_id: int = Form(...),
    sample: UploadFile = Form(...),
    append: bool = Form(False),
) -> dict:
    """Foydalanuvchi ovoz namunasini saqlaydi va speaker latentlarini hisoblaydi.

    append=False (standart): oldingi namunalar o'chiriladi (yangi ovoz).
    append=True: yangi namuna qo'shiladi (sifatni oshiradi).
    """
    udir = _user_dir(user_id)
    content = await sample.read()

    if not append:
        # Eski namunalar va keshni tozalaymiz
        for p in udir.glob("sample_*.wav"):
            p.unlink(missing_ok=True)
        _latents_path(user_id).unlink(missing_ok=True)
        _latent_cache.pop(user_id, None)
        (VOICES_DIR / f"{user_id}.wav").unlink(missing_ok=True)

    idx = len(list(udir.glob("sample_*.wav"))) + 1
    raw_path = udir / f"_raw_{uuid.uuid4().hex}{Path(sample.filename or '').suffix or '.wav'}"
    sample_path = udir / f"sample_{idx}.wav"
    raw_path.write_bytes(content)

    try:
        duration = _preprocess_reference(raw_path, sample_path)
    except Exception as e:  # noqa: BLE001
        logger.exception("Referens audioni qayta ishlashda xato")
        raise HTTPException(status_code=400, detail=f"Audio o'qib bo'lmadi: {e}")
    finally:
        raw_path.unlink(missing_ok=True)

    if duration < 2.0:
        sample_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Namuna juda qisqa (tozalashdan keyin < 2s).")

    # Speaker latentlarini darhol hisoblab keshlaymiz (klonlash tez bo'lishi uchun)
    try:
        gpt_cond_latent, speaker_embedding = _compute_latents(user_id)
        _save_latents(user_id, gpt_cond_latent, speaker_embedding)
        _latent_cache[user_id] = (gpt_cond_latent, speaker_embedding)
    except Exception as e:  # noqa: BLE001
        logger.exception("Latent hisoblashda xato")
        raise HTTPException(status_code=500, detail=f"Speaker tahlil qilinmadi: {e}")

    samples_count = len(list(udir.glob("sample_*.wav")))
    logger.info("Enroll: user=%s, namunalar=%s, davomiylik=%.1fs", user_id, samples_count, duration)
    return {"status": "enrolled", "user_id": user_id, "samples": samples_count, "duration": round(duration, 1)}


@app.post("/clone")
async def clone(user_id: int = Form(...), text: str = Form(""), lang: str = Form(DEFAULT_LANG)):
    """Saqlangan ovoz bilan matnni o'qiydi (sozlangan inference)."""
    if not _has_voice(user_id):
        raise HTTPException(status_code=404, detail="Ovoz namunasi topilmadi. Avval namuna yuboring.")

    text = (text or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Matn bo'sh.")

    import numpy as np
    import soundfile as sf

    out_path = OUT_DIR / f"clone_{user_id}_{uuid.uuid4().hex}.wav"
    try:
        xtts = _get_model()
        gpt_cond_latent, speaker_embedding = _load_latents(user_id)

        def _infer(split: bool):
            return xtts.inference(
                text=text,
                language=lang,
                gpt_cond_latent=gpt_cond_latent,
                speaker_embedding=speaker_embedding,
                temperature=TEMPERATURE,
                length_penalty=LENGTH_PENALTY,
                repetition_penalty=REPETITION_PENALTY,
                top_k=TOP_K,
                top_p=TOP_P,
                speed=SPEED,
                enable_text_splitting=split,
            )

        try:
            result = _infer(split=True)
        except Exception as e:  # noqa: BLE001
            # Text splitting muvaffaqiyatsiz (masalan, spacy yo'q) — o'zimiz bo'lamiz
            logger.warning("Text splitting muvaffaqiyatsiz, fallback: %s", e)
            result = _infer_chunked(xtts, text, lang, gpt_cond_latent, speaker_embedding)

        wav = result["wav"] if isinstance(result, dict) else result
        wav = np.asarray(wav, dtype=np.float32).reshape(-1)
        # Sifat tekshiruvi: agar natijada artefakt (cho'zilgan sukunat yoki g'alati
        # uzunlik) ko'rinsa, bir marta qayta generatsiya qilamiz (XTTS stoxastik).
        if _looks_degenerate(wav, text):
            logger.info("Natija sifatsiz ko'rindi — qayta generatsiya.")
            try:
                retry = _infer(split=True)
                rwav = retry["wav"] if isinstance(retry, dict) else retry
                rwav = np.asarray(rwav, dtype=np.float32).reshape(-1)
                if not _looks_degenerate(rwav, text):
                    wav = rwav
            except Exception:  # noqa: BLE001
                pass

        audio = _normalize_output(wav, OUT_SR)
        sf.write(str(out_path), audio, OUT_SR, subtype="PCM_16")
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        logger.exception("Klonlash xatosi")
        raise HTTPException(status_code=500, detail=str(e))

    return FileResponse(str(out_path), media_type="audio/wav", filename="cloned.wav")


@app.get("/has-voice/{user_id}")
def has_voice(user_id: int) -> dict:
    paths = _sample_paths(user_id)
    return {"enrolled": _has_voice(user_id), "samples": len(paths)}


@app.delete("/voice/{user_id}")
def delete_voice(user_id: int) -> dict:
    import shutil

    existed = _has_voice(user_id)
    udir = VOICES_DIR / str(user_id)
    if udir.exists():
        shutil.rmtree(udir, ignore_errors=True)
    (VOICES_DIR / f"{user_id}.wav").unlink(missing_ok=True)
    _latent_cache.pop(user_id, None)
    return {"deleted": existed}
