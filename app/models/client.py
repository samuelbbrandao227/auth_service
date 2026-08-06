import uuid

from sqlalchemy import String
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class OAuthClient(Base):
    """Representa uma aplicação registrada que pode consumir o auth-service."""

    __tablename__ = "oauth_clients"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    client_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    client_secret_hash: Mapped[str] = mapped_column(String(255))  # vazio para clients públicos (SPA/mobile + PKCE)
    name: Mapped[str] = mapped_column(String(255))
    grant_types: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)  # authorization_code, client_credentials, refresh_token
    redirect_uris: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    allowed_scopes: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    is_confidential: Mapped[bool] = mapped_column(default=True)
