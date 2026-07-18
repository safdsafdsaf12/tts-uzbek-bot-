import subprocess


def _run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def build_filter(speed: float, pitch: float) -> str:
    pitch = max(0.5, min(2.0, pitch))
    speed = max(0.5, min(2.0, speed))
    base_rate = 48000
    return f"asetrate={base_rate}*{pitch},aresample={base_rate},atempo={1.0 / pitch},atempo={speed}"


def to_mp3(input_audio: str, output_mp3: str, speed: float, pitch: float) -> None:
    flt = build_filter(speed=speed, pitch=pitch)
    _run(
        [
            "ffmpeg",
            "-y",
            "-i",
            input_audio,
            "-vn",
            "-ac",
            "1",
            "-ar",
            "48000",
            "-filter:a",
            flt,
            "-codec:a",
            "libmp3lame",
            "-q:a",
            "4",
            output_mp3,
        ]
    )


def to_ogg_opus(input_audio: str, output_ogg: str, speed: float, pitch: float) -> None:
    flt = build_filter(speed=speed, pitch=pitch)
    _run(
        [
            "ffmpeg",
            "-y",
            "-i",
            input_audio,
            "-vn",
            "-ac",
            "1",
            "-ar",
            "48000",
            "-filter:a",
            flt,
            "-c:a",
            "libopus",
            "-b:a",
            "48k",
            "-vbr",
            "on",
            output_ogg,
        ]
    )
