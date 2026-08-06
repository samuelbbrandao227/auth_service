from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api.routes import auth, oauth2, users
from app.core.config import settings
from app.core.rate_limit import limiter

app = FastAPI(
    title=settings.app_name,
    description="Microsserviço de autenticação reutilizável (OAuth2 + JWT)",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_allowed_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.include_router(auth.router)
app.include_router(oauth2.router)
app.include_router(users.router)


@app.get("/health", tags=["infra"])
async def health():
    """Usado pelo HEALTHCHECK do Docker e por probes de liveness/readiness."""
    return {"status": "ok"}
