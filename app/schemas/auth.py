from pydantic import BaseModel, EmailStr


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str | None = None
    token_type: str = "Bearer"
    expires_in: int
    scope: str


class AuthorizeRequest(BaseModel):
    client_id: str
    redirect_uri: str
    response_type: str = "code"
    scope: str = ""
    state: str | None = None
    code_challenge: str
    code_challenge_method: str = "S256"


class TokenRequest(BaseModel):
    """Corpo do /oauth/token — os campos usados dependem do grant_type (RFC 6749)."""

    grant_type: str  # authorization_code | client_credentials | refresh_token
    code: str | None = None
    redirect_uri: str | None = None
    code_verifier: str | None = None
    refresh_token: str | None = None
    client_id: str
    client_secret: str | None = None
    scope: str | None = None
