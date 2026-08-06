"""
CLI para registrar um OAuth Client (aplicação consumidora do auth-service).

Uso:
  # Client confidencial (machine-to-machine, ex: outro microsserviço)
  python -m scripts.create_client \
      --client-id service-b --name "Service B" \
      --grant-types client_credentials --scopes service --confidential

  # Client público (SPA/mobile, usa PKCE, sem client_secret)
  python -m scripts.create_client \
      --client-id spa-app --name "SPA App" \
      --grant-types authorization_code refresh_token \
      --redirect-uris https://app.example.com/callback \
      --scopes openid profile
"""
import argparse
import asyncio
import secrets
import sys

from app.core.database import async_session
from app.core.security import hash_password
from app.models.client import OAuthClient


async def create_client(
    client_id: str,
    name: str,
    grant_types: list[str],
    redirect_uris: list[str],
    scopes: list[str],
    confidential: bool,
) -> None:
    client_secret = None
    secret_hash = ""
    if confidential:
        client_secret = secrets.token_urlsafe(32)
        secret_hash = hash_password(client_secret)

    async with async_session() as db:
        client = OAuthClient(
            client_id=client_id,
            client_secret_hash=secret_hash,
            name=name,
            grant_types=grant_types,
            redirect_uris=redirect_uris,
            allowed_scopes=scopes,
            is_confidential=confidential,
        )
        db.add(client)
        await db.commit()

    print(f"Client '{client_id}' criado com sucesso.")
    if client_secret:
        print(f"client_secret (guarde em local seguro, não será mostrado novamente): {client_secret}")
    else:
        print("Client público — sem client_secret, use PKCE no fluxo authorization_code.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Registra um novo OAuth Client no auth-service")
    parser.add_argument("--client-id", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--grant-types", nargs="+", required=True, choices=[
        "authorization_code", "client_credentials", "refresh_token",
    ])
    parser.add_argument("--redirect-uris", nargs="*", default=[])
    parser.add_argument("--scopes", nargs="+", default=["openid"])
    parser.add_argument("--confidential", action="store_true", help="Client confidencial (gera client_secret)")

    args = parser.parse_args()

    if "authorization_code" in args.grant_types and not args.redirect_uris:
        print("Erro: --redirect-uris é obrigatório para grant_type authorization_code", file=sys.stderr)
        sys.exit(1)

    asyncio.run(create_client(
        client_id=args.client_id,
        name=args.name,
        grant_types=args.grant_types,
        redirect_uris=args.redirect_uris,
        scopes=args.scopes,
        confidential=args.confidential,
    ))


if __name__ == "__main__":
    main()
