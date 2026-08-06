import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _read_key(path_value: str) -> str:
    path = Path(path_value)
    if not path.is_absolute():
        path = PROJECT_ROOT / path

    if not path.exists():
        fallback = PROJECT_ROOT / "keys" / path.name
        if fallback.exists():
            path = fallback

    if not path.exists():
        raise FileNotFoundError(f"Chave JWT não encontrada em: {path}")

    return path.read_text()


_PRIVATE_KEY = _read_key(settings.jwt_private_key_path)
_PUBLIC_KEY = _read_key(settings.jwt_public_key_path)

# kid fixo de exemplo — em produção, gerenciar múltiplas chaves para rotação
_KEY_ID = "auth-service-key-1"


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(
    subject: str,
    scopes: list[str],
    client_id: str,
    extra_claims: dict[str, Any] | None = None,
) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "iss": settings.jwt_issuer,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
        "jti": str(uuid.uuid4()),
        "scope": " ".join(scopes),
        "client_id": client_id,
        "type": "access_token",
    }
    if extra_claims:
        payload.update(extra_claims)

    return jwt.encode(
        payload,
        _PRIVATE_KEY,
        algorithm=settings.jwt_algorithm,
        headers={"kid": _KEY_ID},
    )


def decode_access_token(token: str) -> dict[str, Any]:
    """Levanta JWTError se o token for inválido, expirado ou mal-assinado."""
    return jwt.decode(
        token,
        _PUBLIC_KEY,
        algorithms=[settings.jwt_algorithm],
        issuer=settings.jwt_issuer,
    )


def get_jwks() -> dict:
    """Expõe a chave pública em formato JWK para os demais serviços validarem o JWT."""
    from jose.backends.cryptography_backend import CryptographyRSAKey

    key = CryptographyRSAKey(_PUBLIC_KEY, algorithm=settings.jwt_algorithm)
    jwk_dict = key.to_dict()
    jwk_dict.update({"kid": _KEY_ID, "use": "sig", "alg": settings.jwt_algorithm})
    return {"keys": [jwk_dict]}
