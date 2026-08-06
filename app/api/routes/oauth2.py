import base64
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.rate_limit import limiter
from app.core.security import create_access_token, get_jwks, verify_password
from app.models.client import OAuthClient
from app.models.token import AuthorizationCode
from app.models.user import User
from app.schemas.auth import AuthorizeRequest, TokenRequest, TokenResponse
from app.services import auth_service

router = APIRouter(prefix="/oauth", tags=["oauth2"])


@router.get("/.well-known/jwks.json")
async def jwks():
    """Endpoint público consumido por TODOS os demais microsserviços para
    validar o JWT localmente, sem depender do auth-service em runtime."""
    return get_jwks()


@router.post("/authorize")
async def authorize(payload: AuthorizeRequest, user_id: str, db: AsyncSession = Depends(get_db)):
    """Emite um Authorization Code de uso único (fluxo Authorization Code + PKCE).
    Em produção, 'user_id' viria de uma sessão de login já estabelecida (cookie),
    não de um parâmetro direto — simplificado aqui para fins de arquitetura."""
    result = await db.execute(select(OAuthClient).where(OAuthClient.client_id == payload.client_id))
    client = result.scalar_one_or_none()
    if not client or payload.redirect_uri not in client.redirect_uris:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="client_id ou redirect_uri inválidos")

    code = secrets.token_urlsafe(32)
    auth_code = AuthorizationCode(
        code=code,
        client_id=payload.client_id,
        user_id=user_id,
        redirect_uri=payload.redirect_uri,
        code_challenge=payload.code_challenge,
        code_challenge_method=payload.code_challenge_method,
        scope=payload.scope,
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=settings.auth_code_expire_seconds),
    )
    db.add(auth_code)
    await db.commit()

    return {"code": code, "state": payload.state}


def _verify_pkce(code_verifier: str, code_challenge: str) -> bool:
    digest = hashlib.sha256(code_verifier.encode()).digest()
    computed = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    return secrets.compare_digest(computed, code_challenge)


@router.post("/token", response_model=TokenResponse)
@limiter.limit(settings.rate_limit_login)
async def token(request: Request, payload: TokenRequest, db: AsyncSession = Depends(get_db)):
    """Endpoint único de emissão de token — comporta-se conforme o grant_type (RFC 6749)."""

    if payload.grant_type == "authorization_code":
        return await _handle_authorization_code(payload, db)

    if payload.grant_type == "client_credentials":
        return await _handle_client_credentials(payload, db)

    if payload.grant_type == "refresh_token":
        return await _handle_refresh_token(payload, db)

    raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="grant_type não suportado")


async def _handle_authorization_code(payload: TokenRequest, db: AsyncSession) -> TokenResponse:
    result = await db.execute(select(AuthorizationCode).where(AuthorizationCode.code == payload.code))
    auth_code = result.scalar_one_or_none()

    if not auth_code or auth_code.used or auth_code.client_id != payload.client_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Código de autorização inválido")
    if auth_code.expires_at < datetime.now(timezone.utc):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Código expirado")
    if auth_code.redirect_uri != payload.redirect_uri:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="redirect_uri não confere")
    if not payload.code_verifier or not _verify_pkce(payload.code_verifier, auth_code.code_challenge):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="PKCE inválido")

    auth_code.used = True  # uso único

    user_result = await db.execute(select(User).where(User.id == auth_code.user_id))
    user = user_result.scalar_one_or_none()
    if not user:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Usuário não encontrado")

    scopes = auth_code.scope.split() if auth_code.scope else ["openid"]
    access_token, refresh_token = await auth_service.issue_token_pair(db, user, payload.client_id, scopes)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.access_token_expire_minutes * 60,
        scope=" ".join(scopes),
    )


async def _handle_client_credentials(payload: TokenRequest, db: AsyncSession) -> TokenResponse:
    """Machine-to-machine: outro microsserviço se autentica com client_id/client_secret."""
    result = await db.execute(select(OAuthClient).where(OAuthClient.client_id == payload.client_id))
    client = result.scalar_one_or_none()

    if not client or "client_credentials" not in client.grant_types:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Client inválido")
    if not payload.client_secret or not verify_password(payload.client_secret, client.client_secret_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="client_secret inválido")

    scopes = client.allowed_scopes or ["service"]
    access_token = create_access_token(subject=client.client_id, scopes=scopes, client_id=client.client_id)

    return TokenResponse(access_token=access_token, expires_in=settings.access_token_expire_minutes * 60, scope=" ".join(scopes))


async def _handle_refresh_token(payload: TokenRequest, db: AsyncSession) -> TokenResponse:
    if not payload.refresh_token:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="refresh_token ausente")

    rotated = await auth_service.rotate_refresh_token(db, payload.refresh_token, payload.client_id)
    if not rotated:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="refresh_token inválido, expirado ou revogado")

    access_token, new_refresh = rotated
    return TokenResponse(
        access_token=access_token,
        refresh_token=new_refresh,
        expires_in=settings.access_token_expire_minutes * 60,
        scope="openid profile",
    )


@router.post("/revoke", status_code=status.HTTP_204_NO_CONTENT)
async def revoke(refresh_token: str, db: AsyncSession = Depends(get_db)):
    """RFC 7009 — logout / revogação explícita de refresh token."""
    await auth_service.revoke_refresh_token(db, refresh_token)
