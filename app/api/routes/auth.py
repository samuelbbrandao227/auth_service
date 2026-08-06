from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.rate_limit import limiter
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, db: AsyncSession = Depends(get_db)):
    user = await auth_service.register_user(db, payload.email, payload.password)
    return {"id": str(user.id), "email": user.email}


@router.post("/login", response_model=TokenResponse)
@limiter.limit(settings.rate_limit_login)
async def login(request: Request, payload: LoginRequest, db: AsyncSession = Depends(get_db)):
    """Login direto (Resource Owner Password) — indicado apenas para clientes de
    primeira parte confiáveis. Para SPAs/mobile de terceiros, usar /oauth/authorize."""
    user = await auth_service.authenticate_user(db, payload.email, payload.password)
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Credenciais inválidas")

    access_token, refresh_token = await auth_service.issue_token_pair(
        db, user, client_id="first-party-app", scopes=["openid", "profile"]
    )
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=900,
        scope="openid profile",
    )
