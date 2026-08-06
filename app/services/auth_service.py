import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import create_access_token, hash_password, verify_password
from app.models.token import RefreshToken
from app.models.user import User


def _hash_token(raw_token: str) -> str:
    # Refresh token é opaco: guardamos só o hash (SHA-256), nunca o valor puro no banco
    return hashlib.sha256(raw_token.encode()).hexdigest()


async def register_user(db: AsyncSession, email: str, password: str) -> User:
    user = User(email=email, password_hash=hash_password(password))
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def authenticate_user(db: AsyncSession, email: str, password: str) -> User | None:
    result = await db.execute(select(User).where(User.email == email, User.is_active == True))  # noqa: E712
    user = result.scalar_one_or_none()
    if not user or not verify_password(password, user.password_hash):
        return None
    return user


async def issue_token_pair(db: AsyncSession, user: User, client_id: str, scopes: list[str]):
    access_token = create_access_token(
        subject=str(user.id),
        scopes=scopes,
        client_id=client_id,
        extra_claims={"roles": user.roles.split(",")},
    )

    raw_refresh = secrets.token_urlsafe(64)
    refresh = RefreshToken(
        token_hash=_hash_token(raw_refresh),
        user_id=user.id,
        client_id=client_id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days),
    )
    db.add(refresh)
    await db.commit()

    return access_token, raw_refresh


async def rotate_refresh_token(db: AsyncSession, raw_refresh_token: str, client_id: str):
    """Valida o refresh token, revoga-o e emite um novo par (rotação = mitigação de replay)."""
    token_hash = _hash_token(raw_refresh_token)
    result = await db.execute(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    stored = result.scalar_one_or_none()

    if not stored or stored.revoked or stored.client_id != client_id:
        return None
    if stored.expires_at < datetime.now(timezone.utc):
        return None

    stored.revoked = True  # invalida o antigo imediatamente

    user_result = await db.execute(select(User).where(User.id == stored.user_id))
    user = user_result.scalar_one_or_none()
    if not user:
        return None

    access_token, new_refresh = await issue_token_pair(db, user, client_id, scopes=["openid", "profile"])
    return access_token, new_refresh


async def revoke_refresh_token(db: AsyncSession, raw_refresh_token: str) -> bool:
    token_hash = _hash_token(raw_refresh_token)
    result = await db.execute(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    stored = result.scalar_one_or_none()
    if not stored:
        return False
    stored.revoked = True
    await db.commit()
    return True
