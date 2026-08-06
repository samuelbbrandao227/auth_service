import pytest
from httpx import AsyncClient, ASGITransport

from app.main import app


@pytest.mark.asyncio
async def test_health():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_register_and_login(monkeypatch):
    """Fluxo básico: registra usuário e faz login, validando estrutura do token."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        email = "teste@example.com"
        password = "SenhaForte123!"

        register_resp = await client.post("/auth/register", json={"email": email, "password": password})
        assert register_resp.status_code in (201, 400)  # 400 se já existir de um run anterior

        login_resp = await client.post("/auth/login", json={"email": email, "password": password})
        assert login_resp.status_code == 200
        body = login_resp.json()
        assert "access_token" in body
        assert body["token_type"] == "Bearer"
