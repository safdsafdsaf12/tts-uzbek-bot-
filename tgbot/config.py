"""Bot konfiguratsiyasi va konstantalar."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# Loyiha ildizi
BASE_DIR = Path(__file__).resolve().parent.parent

# .env faylni yuklash
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class VoiceOption:
    """TTS ovoz varianti."""
    code: str          # Edge TTS ovoz kodi
    label: str         # Foydalanuvchiga ko'rinadigan nom
    emoji: str


@dataclass(frozen=True)
class SpeedOption:
    """Tezlik varianti."""
    value: float
    label: str
    emoji: str


@dataclass(frozen=True)
class EffectOption:
    """Audio effekt varianti."""
    code: str
    label: str
    emoji: str


# Mavjud ovozlar
VOICES: dict[str, VoiceOption] = {
    "male": VoiceOption("uz-UZ-SardorNeural", "Erkak (Sardor)", "👨"),
    "female": VoiceOption("uz-UZ-MadinaNeural", "Ayol (Madina)", "👩"),
}

# Tezlik variantlari
SPEEDS: dict[str, SpeedOption] = {
    "slow": SpeedOption(0.7, "Sekin", "🐢"),
    "normal": SpeedOption(1.0, "Oddiy", "⏺"),
    "fast": SpeedOption(1.3, "Tez", "🏃"),
    "veryfast": SpeedOption(1.7, "Juda tez", "🚀"),
}

# Audio effektlar
EFFECTS: dict[str, EffectOption] = {
    "none": EffectOption("none", "Oddiy", "⚪"),
    "robot": EffectOption("robot", "Robot", "🤖"),
    "chipmunk": EffectOption("chipmunk", "Chipmunk", "🐿"),
    "deep": EffectOption("deep", "Yo'g'on ovoz", "🔈"),
    "demon": EffectOption("demon", "Dev (demon)", "👹"),
    "echo": EffectOption("echo", "Aks-sado", "🔊"),
    "cave": EffectOption("cave", "G'or", "🕳"),
    "stadium": EffectOption("stadium", "Stadion", "🏟"),
    "bass": EffectOption("bass", "Bass boost", "🔉"),
    "phone": EffectOption("phone", "Telefon", "📞"),
    "radio": EffectOption("radio", "Eski radio", "📻"),
    "underwater": EffectOption("underwater", "Suv ostida", "🌊"),
    "tremolo": EffectOption("tremolo", "Titroq", "📳"),
    "vibrato": EffectOption("vibrato", "Vibrato", "🎶"),
    "drunk": EffectOption("drunk", "Mast", "🍺"),
    "space": EffectOption("space", "Kosmik", "🚀"),
    "eightd": EffectOption("eightd", "8D audio", "🎧"),
    "chorus": EffectOption("chorus", "Xor", "👥"),
}


def _parse_admin_ids(raw: str) -> tuple[int, ...]:
    """ADMIN_IDS env qatorini (vergul/probel bilan ajratilgan) int to'plamiga aylantiradi."""
    ids: list[int] = []
    for part in raw.replace(";", ",").replace(" ", ",").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            ids.append(int(part))
        except ValueError:
            continue
    return tuple(dict.fromkeys(ids))  # tartibni saqlab, takrorlarni olib tashlaydi


@dataclass
class Settings:
    """Global bot sozlamalari."""
    token: str = field(default_factory=lambda: os.getenv("TELEGRAM_BOT_TOKEN", ""))
    max_text_length: int = 3000
    rate_limit_seconds: float = 2.0          # Bitta user uchun so'rovlar orasidagi minimal vaqt
    data_dir: Path = field(default_factory=lambda: BASE_DIR / "data")
    temp_dir: Path = field(default_factory=lambda: BASE_DIR / "data" / "temp")
    settings_file: Path = field(default_factory=lambda: BASE_DIR / "data" / "user_settings.json")
    stats_file: Path = field(default_factory=lambda: BASE_DIR / "data" / "stats.json")

    # Ma'lumotlar bazasi. Bo'sh bo'lsa — lokal SQLite (data/bot.db) ishlatiladi.
    # Postgres uchun: BOT_DATABASE_URL=postgresql+asyncpg://user:pass@host:5432/db
    database_url: str = field(default_factory=lambda: os.getenv("BOT_DATABASE_URL", ""))

    # XTTS ovoz klonlash mikroservisi
    xtts_url: str = field(default_factory=lambda: os.getenv("XTTS_URL", "http://127.0.0.1:8100"))
    xtts_lang: str = field(default_factory=lambda: os.getenv("XTTS_LANG", "tr"))
    xtts_timeout: float = 180.0          # klonlash CPU da sekin bo'lishi mumkin
    voice_sample_min_seconds: int = 5    # ovoz namunasi uchun minimal davomiylik

    # Admin panel: vergul bilan ajratilgan Telegram user ID lar (ADMIN_IDS)
    admin_ids: tuple[int, ...] = field(
        default_factory=lambda: _parse_admin_ids(os.getenv("ADMIN_IDS", ""))
    )

    # To'lov / balans tizimi
    tts_price: int = field(default_factory=lambda: int(os.getenv("TTS_PRICE", "1500")))  # 1 ta TTS narxi (so'm)
    currency: str = "so'm"
    payment_card: str = field(default_factory=lambda: os.getenv("PAYMENT_CARD", ""))      # to'lov kartasi raqami
    payment_card_holder: str = field(default_factory=lambda: os.getenv("PAYMENT_CARD_HOLDER", ""))
    min_topup: int = field(default_factory=lambda: int(os.getenv("MIN_TOPUP", "1500")))  # minimal to'ldirish

    # Standart user sozlamalari
    default_voice: str = "female"
    default_speed: str = "normal"
    default_effect: str = "none"

    def __post_init__(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.temp_dir.mkdir(parents=True, exist_ok=True)

    def is_admin(self, user_id: int) -> bool:
        """Foydalanuvchi admin ekanligini tekshiradi."""
        return user_id in self.admin_ids


settings = Settings()
