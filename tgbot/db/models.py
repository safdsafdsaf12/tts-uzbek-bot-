"""Ma'lumotlar bazasi modellari (jadvallar)."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import BigInteger, DateTime, Integer, String, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    """Foydalanuvchi va uning sozlamalari."""
    __tablename__ = "users"

    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)

    # Profil ma'lumotlari (Telegram'dan)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    first_name: Mapped[str | None] = mapped_column(String(128), nullable=True)

    # Sozlamalar (config.py dagi kalitlar: male/female, slow/normal/..., none/robot/...)
    voice: Mapped[str] = mapped_column(String(16), default="female")
    speed: Mapped[str] = mapped_column(String(16), default="normal")
    effect: Mapped[str] = mapped_column(String(16), default="none")

    # Ovoz klonlash: rejim yoqilganmi (foydalanuvchi o'z ovozida tinglashni xohlaydimi)
    clone_mode: Mapped[bool] = mapped_column(default=False)

    # Moderatsiya: admin tomonidan bloklangan foydalanuvchi botdan foydalana olmaydi
    is_banned: Mapped[bool] = mapped_column(default=False)

    # Balans (admin tomonidan boshqariladi — kredit yoki so'm)
    balance: Mapped[int] = mapped_column(Integer, default=0)

    # Statistika
    requests: Mapped[int] = mapped_column(Integer, default=0)
    chars: Mapped[int] = mapped_column(Integer, default=0)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )


class UsageLog(Base):
    """Har bir TTS so'rovi yozuvi (statistika va tahlil uchun)."""
    __tablename__ = "usage_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    chars: Mapped[int] = mapped_column(Integer, default=0)
    voice: Mapped[str] = mapped_column(String(16))
    speed: Mapped[str] = mapped_column(String(16))
    effect: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )


class TopUp(Base):
    """Balansni to'ldirish so'rovi (admin tasdiqlashini kutadi)."""
    __tablename__ = "topups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    amount: Mapped[int] = mapped_column(Integer, default=0)
    # status: pending | approved | rejected
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    # foydalanuvchi yuborgan chek (screenshot) file_id si
    receipt_file_id: Mapped[str | None] = mapped_column(String(256), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PromoCode(Base):
    """Promokod: admin yaratadi, foydalanuvchi kiritib balans oladi."""
    __tablename__ = "promocodes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # Kodning o'zi (katta harfda saqlanadi, noyob)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    # Har bir ishlatishda beriladigan balans (so'm)
    amount: Mapped[int] = mapped_column(Integer, default=0)
    # Maksimal foydalanishlar soni (0 = cheksiz)
    max_uses: Mapped[int] = mapped_column(Integer, default=1)
    # Hozirgacha necha marta ishlatilgan
    used_count: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )


class PromoRedemption(Base):
    """Promokoddan foydalanish yozuvi (bir user bir kodni faqat bir marta ishlatadi)."""
    __tablename__ = "promo_redemptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    promo_id: Mapped[int] = mapped_column(Integer, index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    amount: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )
