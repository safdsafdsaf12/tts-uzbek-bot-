from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    telegram_bot_token: str = ""
    database_url: str
    redis_url: str
    audio_dir: str = "/var/tts-audio"
    api_base_url: str = "http://api:8000"
    public_base_url: str = "http://localhost:8000"
    retention_days: int = 7

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
