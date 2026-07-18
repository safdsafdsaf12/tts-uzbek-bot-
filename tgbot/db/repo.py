"""Ma'lumotlar bazasi operatsiyalari (repository)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import desc, func, select

from ..config import settings
from .engine import get_session
from .models import PromoCode, PromoRedemption, TopUp, UsageLog, User


async def get_or_create_user(
    user_id: int,
    username: str | None = None,
    first_name: str | None = None,
) -> dict[str, str]:
    """Foydalanuvchini oladi yoki yaratadi. Sozlamalar dict qaytaradi."""
    async with get_session() as session:
        user = await session.get(User, user_id)
        if user is None:
            user = User(
                user_id=user_id,
                username=username,
                first_name=first_name,
                voice=settings.default_voice,
                speed=settings.default_speed,
                effect=settings.default_effect,
            )
            session.add(user)
            await session.commit()
        else:
            # Profil ma'lumotlarini yangilab turamiz
            changed = False
            if username is not None and user.username != username:
                user.username = username
                changed = True
            if first_name is not None and user.first_name != first_name:
                user.first_name = first_name
                changed = True
            if changed:
                await session.commit()
        return {
            "voice": user.voice, "speed": user.speed, "effect": user.effect,
            "clone_mode": bool(user.clone_mode),
        }


async def update_settings(user_id: int, **kwargs: str) -> dict[str, str]:
    """Foydalanuvchi sozlamalarini yangilaydi (voice/speed/effect)."""
    async with get_session() as session:
        user = await session.get(User, user_id)
        if user is None:
            user = User(user_id=user_id)
            session.add(user)
        for key, value in kwargs.items():
            if key in {"voice", "speed", "effect"}:
                setattr(user, key, value)
        await session.commit()
        return {
            "voice": user.voice, "speed": user.speed, "effect": user.effect,
            "clone_mode": bool(user.clone_mode),
        }


async def set_clone_mode(user_id: int, enabled: bool) -> None:
    """Klon rejimini yoqadi/o'chiradi."""
    async with get_session() as session:
        user = await session.get(User, user_id)
        if user is None:
            user = User(user_id=user_id)
            session.add(user)
        user.clone_mode = enabled
        await session.commit()


async def get_clone_mode(user_id: int) -> bool:
    """Klon rejimi yoqilganmi."""
    async with get_session() as session:
        user = await session.get(User, user_id)
        return bool(user.clone_mode) if user else False


async def record_usage(user_id: int, chars: int, voice: str, speed: str, effect: str) -> None:
    """TTS so'rovini qayd etadi va statistikani yangilaydi."""
    async with get_session() as session:
        user = await session.get(User, user_id)
        if user is not None:
            user.requests += 1
            user.chars += chars
        session.add(UsageLog(
            user_id=user_id, chars=chars, voice=voice, speed=speed, effect=effect
        ))
        await session.commit()


# ──────────────────────────── Admin operatsiyalari ────────────────────────────

async def get_admin_stats() -> dict[str, int]:
    """Admin paneli uchun kengaytirilgan statistika."""
    now = _utcnow()
    day_ago = now - timedelta(days=1)
    week_ago = now - timedelta(days=7)
    async with get_session() as session:
        total_users = await session.scalar(select(func.count(User.user_id))) or 0
        total_requests = await session.scalar(
            select(func.coalesce(func.sum(User.requests), 0))
        ) or 0
        total_chars = await session.scalar(
            select(func.coalesce(func.sum(User.chars), 0))
        ) or 0
        banned = await session.scalar(
            select(func.count(User.user_id)).where(User.is_banned.is_(True))
        ) or 0
        clone_users = await session.scalar(
            select(func.count(User.user_id)).where(User.clone_mode.is_(True))
        ) or 0
        # Faol foydalanuvchilar (UsageLog bo'yicha noyob user_id)
        active_24h = await session.scalar(
            select(func.count(func.distinct(UsageLog.user_id))).where(
                UsageLog.created_at >= day_ago
            )
        ) or 0
        active_7d = await session.scalar(
            select(func.count(func.distinct(UsageLog.user_id))).where(
                UsageLog.created_at >= week_ago
            )
        ) or 0
        new_24h = await session.scalar(
            select(func.count(User.user_id)).where(User.created_at >= day_ago)
        ) or 0
        req_24h = await session.scalar(
            select(func.count(UsageLog.id)).where(UsageLog.created_at >= day_ago)
        ) or 0
        return {
            "total_users": int(total_users),
            "total_requests": int(total_requests),
            "total_chars": int(total_chars),
            "banned": int(banned),
            "clone_users": int(clone_users),
            "active_24h": int(active_24h),
            "active_7d": int(active_7d),
            "new_24h": int(new_24h),
            "req_24h": int(req_24h),
        }


async def get_recent_users(limit: int = 10) -> list[dict]:
    """Eng so'nggi ro'yxatdan o'tgan foydalanuvchilar ro'yxati."""
    async with get_session() as session:
        result = await session.scalars(
            select(User).order_by(desc(User.created_at)).limit(limit)
        )
        return [_user_brief(u) for u in result.all()]


async def get_top_users(limit: int = 10) -> list[dict]:
    """So'rovlar soni bo'yicha eng faol foydalanuvchilar."""
    async with get_session() as session:
        result = await session.scalars(
            select(User).order_by(desc(User.requests)).limit(limit)
        )
        return [_user_brief(u) for u in result.all()]


async def find_user(user_id: int) -> dict | None:
    """Bitta foydalanuvchining to'liq ma'lumotlarini qaytaradi."""
    async with get_session() as session:
        user = await session.get(User, user_id)
        if user is None:
            return None
        return _user_full(user)


async def find_user_by_username(username: str) -> dict | None:
    """Username bo'yicha foydalanuvchini topadi (katta-kichik harf farqsiz)."""
    uname = username.lstrip("@").strip()
    if not uname:
        return None
    async with get_session() as session:
        user = await session.scalar(
            select(User).where(func.lower(User.username) == uname.lower())
        )
        return _user_full(user) if user else None


def _user_full(user: User) -> dict:
    """Foydalanuvchi haqida to'liq ma'lumot (karta uchun)."""
    return {
        **_user_brief(user),
        "voice": user.voice,
        "speed": user.speed,
        "effect": user.effect,
        "clone_mode": bool(user.clone_mode),
        "chars": user.chars,
    }


async def set_banned(user_id: int, banned: bool) -> bool:
    """Foydalanuvchini bloklaydi/blokdan chiqaradi. Topilsa True qaytaradi."""
    async with get_session() as session:
        user = await session.get(User, user_id)
        if user is None:
            return False
        user.is_banned = banned
        await session.commit()
        return True


async def is_banned(user_id: int) -> bool:
    """Foydalanuvchi bloklanganmi."""
    async with get_session() as session:
        user = await session.get(User, user_id)
        return bool(user.is_banned) if user else False


async def delete_user(user_id: int) -> bool:
    """Foydalanuvchini va unга bog'liq barcha yozuvlarni o'chiradi.

    Topilsa True qaytaradi. UsageLog, TopUp, PromoRedemption ham tozalanadi.
    """
    from sqlalchemy import delete as sa_delete

    async with get_session() as session:
        user = await session.get(User, user_id)
        if user is None:
            return False
        await session.execute(sa_delete(UsageLog).where(UsageLog.user_id == user_id))
        await session.execute(sa_delete(TopUp).where(TopUp.user_id == user_id))
        await session.execute(sa_delete(PromoRedemption).where(PromoRedemption.user_id == user_id))
        await session.delete(user)
        await session.commit()
        return True


async def admin_create_user(user_id: int, balance: int = 0) -> tuple[bool, dict | None]:
    """Admin tomonidan foydalanuvchi qo'shadi (boshlang'ich balans bilan).

    (True, user) — yaratildi; (False, mavjud_user) — allaqachon bor.
    """
    async with get_session() as session:
        existing = await session.get(User, user_id)
        if existing is not None:
            return False, _user_brief(existing)
        user = User(
            user_id=user_id,
            voice=settings.default_voice,
            speed=settings.default_speed,
            effect=settings.default_effect,
            balance=max(0, int(balance)),
        )
        session.add(user)
        await session.commit()
        return True, _user_brief(user)


async def get_all_user_ids(include_banned: bool = False) -> list[int]:
    """Broadcast uchun barcha foydalanuvchi ID lari."""
    async with get_session() as session:
        stmt = select(User.user_id)
        if not include_banned:
            stmt = stmt.where(User.is_banned.is_(False))
        result = await session.scalars(stmt)
        return list(result.all())


# ──────────────────────────── Balans operatsiyalari ────────────────────────────

async def get_balance(user_id: int) -> int:
    """Foydalanuvchi balansini qaytaradi (yo'q bo'lsa 0)."""
    async with get_session() as session:
        user = await session.get(User, user_id)
        return int(user.balance) if user else 0


async def adjust_balance(user_id: int, delta: int) -> int | None:
    """Balansga delta ni ATOMIK qo'shadi (manfiy bo'lsa ayiradi).

    Balans 0 dan past tushmaydi. Foydalanuvchi topilmasa None qaytaradi.
    Atomik UPDATE ishlatadi (poyga holatisiz) — pul qaytarish ishonchli.
    """
    from sqlalchemy import case, update

    async with get_session() as session:
        user = await session.get(User, user_id)
        if user is None:
            return None
        # max(0, balance + delta) ni DB darajasida atomik bajaramiz
        new_expr = User.balance + delta
        await session.execute(
            update(User)
            .where(User.user_id == user_id)
            .values(balance=case((new_expr < 0, 0), else_=new_expr))
        )
        await session.commit()
        await session.refresh(user)
        return int(user.balance)


async def set_balance(user_id: int, value: int) -> int | None:
    """Balansni aniq qiymatga o'rnatadi (manfiy bo'lmaydi). Yangi balansni qaytaradi."""
    async with get_session() as session:
        user = await session.get(User, user_id)
        if user is None:
            return None
        user.balance = max(0, int(value))
        await session.commit()
        return int(user.balance)


async def get_balance_totals() -> dict[str, int]:
    """Balanslar bo'yicha umumiy ko'rsatkichlar."""
    async with get_session() as session:
        total = await session.scalar(select(func.coalesce(func.sum(User.balance), 0))) or 0
        with_balance = await session.scalar(
            select(func.count(User.user_id)).where(User.balance > 0)
        ) or 0
        return {"total_balance": int(total), "users_with_balance": int(with_balance)}


async def get_top_balances(limit: int = 10) -> list[dict]:
    """Balansi eng yuqori foydalanuvchilar."""
    async with get_session() as session:
        result = await session.scalars(
            select(User).where(User.balance > 0).order_by(desc(User.balance)).limit(limit)
        )
        return [_user_brief(u) for u in result.all()]


async def charge_for_tts(user_id: int, price: int) -> tuple[bool, int]:
    """TTS uchun balansdan price ni ATOMIK yechadi (poyga holatisiz).

    Yetarli bo'lsa (True, yangi_balans), aks holda (False, joriy_balans) qaytaradi.
    Shartli UPDATE ishlatadi: balans yetarli bo'lsagina yechiladi — bir vaqtda
    kelgan ikki so'rov ikki marta yecha olmaydi.
    """
    from sqlalchemy import update

    async with get_session() as session:
        # Atomik: faqat balance >= price bo'lsa yechamiz
        result = await session.execute(
            update(User)
            .where(User.user_id == user_id, User.balance >= price)
            .values(balance=User.balance - price)
        )
        await session.commit()
        # Yangi balansni o'qiymiz
        user = await session.get(User, user_id)
        if user is None:
            return False, 0
        if result.rowcount and result.rowcount > 0:
            return True, int(user.balance)
        # Yechilmadi — balans yetarli emas
        return False, int(user.balance)


# ──────────────────────────── Balansni to'ldirish (TopUp) ────────────────────────────

async def create_topup(user_id: int, amount: int, receipt_file_id: str | None = None) -> int:
    """Yangi to'ldirish so'rovini yaratadi va uning ID sini qaytaradi."""
    async with get_session() as session:
        topup = TopUp(user_id=user_id, amount=amount, receipt_file_id=receipt_file_id)
        session.add(topup)
        await session.commit()
        await session.refresh(topup)
        return topup.id


async def get_topup(topup_id: int) -> dict | None:
    """Bitta to'ldirish so'rovini qaytaradi."""
    async with get_session() as session:
        t = await session.get(TopUp, topup_id)
        return _topup_brief(t) if t else None


async def decide_topup(topup_id: int, approve: bool) -> dict | None:
    """To'ldirish so'rovini tasdiqlaydi/rad etadi.

    Tasdiqlansa, foydalanuvchi balansiga summa qo'shiladi.
    Natija dict: {status, amount, user_id, new_balance, already}.
    """
    async with get_session() as session:
        t = await session.get(TopUp, topup_id)
        if t is None:
            return None
        if t.status != "pending":
            # Allaqachon hal qilingan
            user = await session.get(User, t.user_id)
            return {
                "status": t.status,
                "amount": t.amount,
                "user_id": t.user_id,
                "new_balance": int(user.balance) if user else 0,
                "already": True,
            }
        t.status = "approved" if approve else "rejected"
        t.decided_at = _utcnow()
        new_balance = 0
        if approve:
            user = await session.get(User, t.user_id)
            if user is not None:
                user.balance = int(user.balance) + t.amount
                new_balance = int(user.balance)
        await session.commit()
        return {
            "status": t.status,
            "amount": t.amount,
            "user_id": t.user_id,
            "new_balance": new_balance,
            "already": False,
        }


async def get_pending_topups(limit: int = 20) -> list[dict]:
    """Tasdiqlashni kutayotgan to'ldirish so'rovlari."""
    async with get_session() as session:
        result = await session.scalars(
            select(TopUp).where(TopUp.status == "pending")
            .order_by(TopUp.created_at).limit(limit)
        )
        return [_topup_brief(t) for t in result.all()]


async def count_pending_topups() -> int:
    """Kutayotgan to'ldirish so'rovlari soni."""
    async with get_session() as session:
        return int(await session.scalar(
            select(func.count(TopUp.id)).where(TopUp.status == "pending")
        ) or 0)


def _topup_brief(t: TopUp) -> dict:
    return {
        "id": t.id,
        "user_id": t.user_id,
        "amount": t.amount,
        "status": t.status,
        "receipt_file_id": t.receipt_file_id,
        "created_at": t.created_at,
    }


# ──────────────────────────── Promokodlar ────────────────────────────

async def create_promocode(code: str, amount: int, max_uses: int = 1) -> tuple[bool, str]:
    """Yangi promokod yaratadi. (ok, xabar) qaytaradi."""
    code = code.strip().upper()
    if not code:
        return False, "empty"
    async with get_session() as session:
        existing = await session.scalar(select(PromoCode).where(PromoCode.code == code))
        if existing is not None:
            return False, "exists"
        session.add(PromoCode(code=code, amount=amount, max_uses=max_uses))
        await session.commit()
        return True, "ok"


async def redeem_promocode(user_id: int, code: str) -> dict:
    """Foydalanuvchi promokodni ishlatadi.

    Natija: {"status": ..., "amount": ..., "new_balance": ...}
    status: ok | not_found | inactive | exhausted | already_used
    """
    code = code.strip().upper()
    async with get_session() as session:
        promo = await session.scalar(select(PromoCode).where(PromoCode.code == code))
        if promo is None:
            return {"status": "not_found"}
        if not promo.is_active:
            return {"status": "inactive"}
        if promo.max_uses != 0 and promo.used_count >= promo.max_uses:
            return {"status": "exhausted"}

        # Shu user shu kodni ilgari ishlatganmi
        already = await session.scalar(
            select(PromoRedemption).where(
                PromoRedemption.promo_id == promo.id,
                PromoRedemption.user_id == user_id,
            )
        )
        if already is not None:
            return {"status": "already_used"}

        # Foydalanuvchini olamiz (yo'q bo'lsa yaratamiz)
        user = await session.get(User, user_id)
        if user is None:
            user = User(user_id=user_id)
            session.add(user)
            await session.flush()

        user.balance = int(user.balance) + promo.amount
        promo.used_count += 1
        session.add(PromoRedemption(promo_id=promo.id, user_id=user_id, amount=promo.amount))
        await session.commit()
        return {"status": "ok", "amount": promo.amount, "new_balance": int(user.balance)}


async def list_promocodes(limit: int = 30) -> list[dict]:
    """Promokodlar ro'yxati (eng yangilari birinchi)."""
    async with get_session() as session:
        result = await session.scalars(
            select(PromoCode).order_by(desc(PromoCode.created_at)).limit(limit)
        )
        return [_promo_brief(p) for p in result.all()]


async def deactivate_promocode(code: str) -> bool:
    """Promokodni o'chiradi (faolsizlantiradi)."""
    code = code.strip().upper()
    async with get_session() as session:
        promo = await session.scalar(select(PromoCode).where(PromoCode.code == code))
        if promo is None:
            return False
        promo.is_active = False
        await session.commit()
        return True


def _promo_brief(p: PromoCode) -> dict:
    return {
        "id": p.id,
        "code": p.code,
        "amount": p.amount,
        "max_uses": p.max_uses,
        "used_count": p.used_count,
        "is_active": bool(p.is_active),
        "created_at": p.created_at,
    }


def _user_brief(user: User) -> dict:
    """Foydalanuvchi haqida qisqa ma'lumot."""
    return {
        "user_id": user.user_id,
        "username": user.username,
        "first_name": user.first_name,
        "requests": user.requests,
        "is_banned": bool(user.is_banned),
        "balance": int(user.balance),
        "created_at": user.created_at,
    }


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)
