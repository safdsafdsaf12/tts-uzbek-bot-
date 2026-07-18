import os

from tts_core.ffmpeg_audio import to_mp3, to_ogg_opus
from tts_core.storage import build_output_paths
from tts_core.tts_engine import engine


async def synthesize(
    text: str, user_id: int, job_id: str, created_at, voice: str, speed: float, pitch: float, audio_dir: str
):
    paths = build_output_paths(audio_dir=audio_dir, user_id=user_id, created_at=created_at, job_id=job_id)
    await engine.synthesize_to_mp3(text=text, voice=voice, output_mp3_path=paths["src"])
    to_mp3(input_audio=paths["src"], output_mp3=paths["mp3"], speed=speed, pitch=pitch)
    to_ogg_opus(input_audio=paths["src"], output_ogg=paths["ogg"], speed=speed, pitch=pitch)
    try:
        os.remove(paths["src"])
    except FileNotFoundError:
        pass
    return {"mp3": paths["mp3"], "ogg": paths["ogg"]}
