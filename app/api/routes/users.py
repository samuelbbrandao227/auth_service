from fastapi import APIRouter, Depends

from app.api.deps import get_current_claims

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me")
async def read_current_user(claims: dict = Depends(get_current_claims)):
    """Exemplo de recurso protegido — mesma lógica de validação (get_current_claims)
    deve ser replicada nos outros microsserviços usando o JWKS deste serviço."""
    return {
        "sub": claims["sub"],
        "scope": claims.get("scope"),
        "roles": claims.get("roles", []),
    }
