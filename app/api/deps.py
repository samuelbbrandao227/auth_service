from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError

from app.core.security import decode_access_token

# tokenUrl aponta para o endpoint real do fluxo OAuth2 (usado apenas para gerar a UI do Swagger)
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/oauth/token")


async def get_current_claims(token: str = Depends(oauth2_scheme)) -> dict:
    """Dependency usada tanto pelo próprio auth-service quanto como referência
    para os demais microsserviços validarem o JWT localmente via JWKS."""
    try:
        return decode_access_token(token)
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido ou expirado",
            headers={"WWW-Authenticate": "Bearer"},
        )


def require_scope(required_scope: str):
    def _checker(claims: dict = Depends(get_current_claims)) -> dict:
        scopes = claims.get("scope", "").split()
        if required_scope not in scopes:
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail=f"Escopo '{required_scope}' requerido")
        return claims

    return _checker
