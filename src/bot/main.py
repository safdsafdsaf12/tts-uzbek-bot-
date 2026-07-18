import asyncio
from io import BytesIO

import httpx
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import BufferedInputFile, Message

from tts_core.config import settings


dp = Dispatcher()


def _parse_voice(value: str) -> str | None:
    v = value.strip().lower()
    if v in {"erkak", "male", "m"}:
        return "male"
    if v in {"ayol", "female", "f"}:
        return "female"
    return None


async def _wait_and_send_voice(client: httpx.AsyncClient, message: Message, job_id: str) -> None:
    for _ in range(30):
        s = await client.get(f"/tts/{job_id}")
        s.raise_for_status()
        data = s.json()
        if data["status"] == "done":
            files = data.get("files", {})
            ogg_id = files.get("ogg")
            mp3_id = files.get("mp3")
            if ogg_id:
                audio = await client.get(f"/download/{ogg_id}")
                audio.raise_for_status()
                await message.answer_voice(BufferedInputFile(audio.content, filename=f"{job_id}.ogg"))
            if mp3_id:
                audio = await client.get(f"/download/{mp3_id}")
                audio.raise_for_status()
                await message.answer_document(BufferedInputFile(audio.content, filename=f"{job_id}.mp3"))
            return
        if data["status"] == "failed":
            await message.answer(f"Xatolik: {data.get('error')}")
            return
        await asyncio.sleep(1)
    await message.answer("Navbatda uzoq kutilyapti, keyinroq /history orqali tekshirib ko‘ring")


@dp.message(Command("start"))
async def start(message: Message) -> None:
    await message.answer("Salom! Matn yuboring, men ovozga aylantirib beraman.")


@dp.message(Command("help"))
async def help_cmd(message: Message) -> None:
    await message.answer("/settings /voice /speed /history")


@dp.message(Command("settings"))
async def settings_cmd(message: Message) -> None:
    try:
        async with httpx.AsyncClient(base_url=settings.api_base_url, timeout=60) as client:
            r = await client.get(f"/users/{message.from_user.id}/settings")
            r.raise_for_status()
            s = r.json()
        await message.answer(f"voice={s['voice']} speed={s['speed']} pitch={s['pitch']}")
    except httpx.RequestError:
        await message.answer("Server bilan bog‘lanib bo‘lmadi")
    except httpx.HTTPStatusError:
        await message.answer("Server xatosi")


@dp.message(Command("voice"))
async def voice_cmd(message: Message) -> None:
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await message.answer("/voice erkak|ayol")
        return
    voice = _parse_voice(parts[1])
    if voice is None:
        await message.answer("/voice erkak|ayol")
        return
    try:
        async with httpx.AsyncClient(base_url=settings.api_base_url, timeout=60) as client:
            r = await client.patch(f"/users/{message.from_user.id}/settings", json={"voice": voice})
            r.raise_for_status()
            s = r.json()
        await message.answer(f"voice={s['voice']} speed={s['speed']} pitch={s['pitch']}")
    except httpx.RequestError:
        await message.answer("Server bilan bog‘lanib bo‘lmadi")
    except httpx.HTTPStatusError:
        await message.answer("Server xatosi")


@dp.message(Command("speed"))
async def speed_cmd(message: Message) -> None:
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await message.answer("/speed 0.5-2.0")
        return
    try:
        speed = float(parts[1].strip())
    except ValueError:
        await message.answer("/speed 0.5-2.0")
        return
    try:
        async with httpx.AsyncClient(base_url=settings.api_base_url, timeout=60) as client:
            r = await client.patch(f"/users/{message.from_user.id}/settings", json={"speed": speed})
            r.raise_for_status()
            s = r.json()
        await message.answer(f"voice={s['voice']} speed={s['speed']} pitch={s['pitch']}")
    except httpx.RequestError:
        await message.answer("Server bilan bog‘lanib bo‘lmadi")
    except httpx.HTTPStatusError:
        await message.answer("Server xatosi")


@dp.message(Command("history"))
async def history_cmd(message: Message) -> None:
    try:
        async with httpx.AsyncClient(base_url=settings.api_base_url, timeout=60) as client:
            r = await client.get(f"/users/{message.from_user.id}/history")
            r.raise_for_status()
            data = r.json()
    except httpx.RequestError:
        await message.answer("Server bilan bog‘lanib bo‘lmadi")
        return
    except httpx.HTTPStatusError:
        await message.answer("Server xatosi")
        return
    items = data.get("items", [])
    if not items:
        await message.answer("History bo‘sh")
        return
    lines: list[str] = []
    for it in items:
        files = it.get("files", {})
        mp3_id = files.get("mp3")
        ogg_id = files.get("ogg")
        line = f"{it['created_at']} {it['status']} {it['job_id']}"
        if ogg_id:
            line += " OGG=ready"
        if mp3_id:
            line += " MP3=ready"
        lines.append(line)
    await message.answer("\n".join(lines[:10]))


@dp.message(F.text)
async def handle_text(message: Message) -> None:
    if not message.text:
        return
    if message.text.startswith("/"):
        return
    try:
        async with httpx.AsyncClient(base_url=settings.api_base_url, timeout=60) as client:
            r = await client.post("/tts", json={"user_id": message.from_user.id, "text": message.text})
            r.raise_for_status()
            job_id = r.json()["job_id"]
            await _wait_and_send_voice(client, message, job_id)
    except httpx.RequestError:
        await message.answer("Server bilan bog‘lanib bo‘lmadi")
    except httpx.HTTPStatusError:
        await message.answer("Server xatosi")


@dp.message(F.document)
async def handle_document(message: Message) -> None:
    doc = message.document
    if doc is None:
        return
    filename = doc.file_name or ""
    ext = filename.lower().split(".")[-1] if "." in filename else ""
    if ext not in {"pdf", "txt"}:
        await message.answer("Faqat PDF yoki TXT yuboring")
        return
    file = await message.bot.get_file(doc.file_id)
    buf = BytesIO()
    await message.bot.download_file(file.file_path, buf)
    buf.seek(0)
    files = {"file": (filename, buf.getvalue(), "application/octet-stream")}
    data = {"user_id": str(message.from_user.id)}
    try:
        async with httpx.AsyncClient(base_url=settings.api_base_url, timeout=120) as client:
            r = await client.post("/tts/file", data=data, files=files)
            r.raise_for_status()
            job_id = r.json()["job_id"]
            await _wait_and_send_voice(client, message, job_id)
    except httpx.RequestError:
        await message.answer("Server bilan bog‘lanib bo‘lmadi")
    except httpx.HTTPStatusError:
        await message.answer("Server xatosi")


async def main() -> None:
    if not settings.telegram_bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN kiritilmagan")
    bot = Bot(settings.telegram_bot_token)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
