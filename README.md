# Auth Service — Microsserviço de Autenticação (OAuth2 + JWT)

Serviço de autenticação **reutilizável** e **stateless**, projetado para ser consumido por múltiplos sistemas/clientes (web, mobile, outros microsserviços) através de um contrato OAuth2 padrão. Containerizado com Docker.

---

## 1. Visão geral da arquitetura

```
                         ┌──────────────────────────────┐
                         │        API Gateway /          │
                         │     Reverse Proxy (Nginx/      │
                         │        Traefik / Kong)         │
                         └───────────────┬────────────────┘
                                         │
              ┌──────────────────────────┼──────────────────────────┐
              │                          │                          │
     ┌────────▼────────┐       ┌─────────▼─────────┐      ┌─────────▼─────────┐
     │  Serviço A       │       │   AUTH SERVICE     │      │  Serviço B         │
     │ (ex: Orders)     │◄─────►│  (OAuth2 + JWT)     │◄────►│ (ex: Billing)      │
     │ valida JWT (JWKS)│       │                     │      │ valida JWT (JWKS)  │
     └──────────────────┘       └─────────┬───────────┘      └────────────────────┘
                                           │
                    ┌──────────────────────┼───────────────────────┐
                    │                      │                       │
             ┌──────▼──────┐       ┌───────▼───────┐       ┌───────▼───────┐
             │ PostgreSQL   │       │     Redis      │       │  Secrets/KMS   │
             │ (users,      │       │ (refresh token │       │ (chaves RSA,   │
             │  clients,    │       │  blacklist,     │       │  rotação de    │
             │  scopes)     │       │  rate limit)    │       │  chaves)       │
             └──────────────┘       └────────────────┘       └───────────────┘
```

**Princípio central:** o Auth Service é o único responsável por emitir e revogar tokens. Os demais serviços **nunca** consultam o banco de usuários — eles apenas validam o JWT localmente usando a chave pública exposta no endpoint JWKS (`/.well-known/jwks.json`). Isso elimina acoplamento e permite escalar os serviços de negócio independentemente.

---

## 2. Por que essa combinação (OAuth2 + JWT)

- **OAuth2** define o *protocolo* (fluxos de autorização, papéis: Resource Owner, Client, Authorization Server, Resource Server).
- **JWT** define o *formato do token* — assinado (RS256, chave assimétrica), auto-contido, verificável offline por qualquer serviço sem round-trip ao Auth Service.
- **Access Token (JWT)**: curta duração (5–15 min), contém `sub`, `scope`, `roles`, `client_id`, `exp`, `iat`, `jti`.
- **Refresh Token (opaco, não-JWT)**: longa duração, armazenado hasheado no banco/Redis, permite revogação real (JWT puro não é revogável sem blacklist).

---

## 3. Fluxos OAuth2 suportados

| Fluxo | Uso |
|---|---|
| **Authorization Code + PKCE** | Apps web/mobile com login de usuário final (SPA, apps nativos) |
| **Client Credentials** | Comunicação machine-to-machine entre microsserviços |
| **Refresh Token** | Renovação de access token sem novo login |
| **Token Introspection** (RFC 7662) | Validação centralizada opcional para clientes legados que não conseguem validar JWT localmente |
| **Token Revocation** (RFC 7009) | Logout / revogação de refresh token |

---

## 4. Estrutura de pastas

```
auth-service/
├── app/
│   ├── main.py                 # bootstrap FastAPI
│   ├── core/
│   │   ├── config.py           # settings via pydantic-settings (.env)
│   │   ├── security.py         # geração/validação JWT, hashing, chaves RSA
│   │   └── database.py         # engine/session SQLAlchemy async
│   ├── models/                 # entidades ORM (User, Client, RefreshToken, Scope)
│   ├── schemas/                # DTOs Pydantic (request/response)
│   ├── services/                # regras de negócio (auth, token, client)
│   └── api/
│       ├── deps.py             # dependências (get_current_user, rate limit)
│       └── routes/
│           ├── auth.py         # /login, /register
│           ├── oauth2.py       # /oauth/authorize, /oauth/token, /oauth/revoke, /jwks.json
│           └── users.py        # /users/me
├── alembic/                    # migrações de banco
├── tests/
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── .env.example
```

---

## 5. Modelo de dados (essencial)

- **User**: id, email, password_hash, is_active, mfa_enabled, created_at
- **Client** (aplicações que consomem o auth service): client_id, client_secret_hash, grant_types, redirect_uris, scopes
- **RefreshToken**: id, user_id, client_id, token_hash, expires_at, revoked
- **AuthorizationCode**: code, client_id, user_id, code_challenge (PKCE), expires_at (curtíssima duração, uso único)

---

## 6. Segurança (pontos não-negociáveis)

- Senhas com **bcrypt/argon2**, nunca texto plano.
- JWT assinado com **RS256** (chave privada só existe no Auth Service; chave pública exposta via JWKS para todos os outros serviços validarem offline).
- Rotação de chaves (`kid` no header do JWT) sem downtime.
- **PKCE obrigatório** em Authorization Code para clientes públicos (SPA/mobile).
- Refresh tokens **rotativos** (a cada uso, um novo é emitido e o antigo é invalidado) — mitiga replay.
- Rate limiting (Redis) em `/oauth/token` e `/login` contra brute-force.
- Todo tráfego atrás de TLS terminado no gateway/reverse proxy.
- Logs de auditoria (login, emissão/revogação de token) sem dados sensíveis.

---

## 7. Containerização (Docker)

- Imagem final **multi-stage**, baseada em `python:3.12-slim`, usuário não-root, sem ferramentas de build no runtime.
- `docker-compose.yml` orquestra: `auth-service`, `postgres`, `redis`, com healthchecks e rede isolada.
- Configuração 100% via variáveis de ambiente (12-factor) — nenhum segredo hardcoded.
- Pronto para rodar atrás de um proxy reverso (Nginx/Traefik) ou API Gateway (Kong) em produção, com TLS e roteamento para os demais microsserviços.

---

## 8. Como os outros microsserviços consomem este serviço

1. Recebem o JWT no header `Authorization: Bearer <token>`.
2. Buscam (e cacham) a chave pública em `GET /.well-known/jwks.json`.
3. Validam assinatura, `exp`, `aud` e `scope`/`roles` **localmente**, sem chamar o Auth Service — baixa latência, sem ponto único de falha por chamada.
4. Apenas em cenários especiais (ex: precisa saber se um refresh token foi revogado em tempo real) usam o endpoint de **introspection**.

---

## 9. Escalabilidade

- Serviço **stateless** (estado fica em Postgres/Redis) → escala horizontalmente atrás do load balancer sem sticky sessions.
- Redis para cache de JWKS, blacklist de tokens revogados e rate limiting.
- Pode ser deployado como serviço único reutilizado por N produtos/times, cada um registrado como um `Client` OAuth2 diferente.

---

## 10. Verificação realizada

Este projeto foi validado de ponta a ponta (não apenas sintaxe):

- App FastAPI sobe e todas as rotas resolvem (`/health`, `/oauth/.well-known/jwks.json`, `/auth/*`, `/oauth/*`, `/users/me`).
- Migração inicial gerada via `alembic revision --autogenerate` contra Postgres real e aplicada com `alembic upgrade head`.
- Fluxo completo testado contra Postgres real: registro → login → recurso protegido (`/users/me`) → refresh com rotação → reuso do refresh antigo bloqueado (401) → revoke → reuso do refresh revogado bloqueado (401).
- Fluxo `client_credentials` (machine-to-machine) testado com secret correto (200) e incorreto (401).
- Fluxo `authorization_code` + PKCE testado com `code_verifier` correto (200) e reuso do mesmo code bloqueado (400, uso único).
- JWT RS256 gerado e validado ponta a ponta; endpoint JWKS retorna chave pública em formato JWK válido.
- Rate limiting (`slowapi`) validado: 6ª tentativa de login em menos de um minuto retorna `429`.
- Suíte `pytest` executando com sucesso.

**Bugs reais encontrados e corrigidos durante a verificação:**
- `EmailStr` do Pydantic exigia o pacote `email-validator`, ausente do `requirements.txt` — adicionado.
- `passlib==1.7.4` (não mantido desde 2020) quebra com `bcrypt>=4.1` (remove o atributo `__about__` usado pela detecção de versão) — fixado `bcrypt==4.0.1`.
- Rate limiting estava configurado (`slowapi`) mas não aplicado a nenhuma rota — decorators adicionados em `/auth/login` e `/oauth/token`, com o `Limiter` movido para `app/core/rate_limit.py` para evitar import circular com `main.py`.
- Faltava `alembic/script.py.mako` (impedia `alembic revision`) e a migração inicial das tabelas — ambos gerados.
- Faltavam `__init__.py` nos pacotes, `.gitignore` e `.dockerignore`.

**Segunda rodada de verificação — mais 3 lacunas reais encontradas:**
- `Redis` estava declarado em `config.py` mas **nunca usado** no código — o rate limiter caía em memória local, o que não funciona corretamente com múltiplas réplicas do serviço (contradizia a arquitetura descrita neste documento). Corrigido: `Limiter` agora usa `storage_uri=settings.redis_url`. Validado via `redis-cli KEYS` mostrando as chaves de rate limit persistidas de fato no Redis.
- Não havia **CORS** configurado — um SPA em outro domínio não conseguiria chamar `/auth/login` ou `/oauth/token` do navegador. Adicionado `CORSMiddleware` configurável via `CORS_ALLOWED_ORIGINS`. Validado com requisição de preflight (`OPTIONS`) retornando o header correto.
- Não havia **nenhuma forma de cadastrar um OAuth Client** — o serviço só emitia tokens para clients que já existissem no banco, mas nada no projeto os criava. Adicionado `scripts/create_client.py` (CLI) para registrar clients confidenciais (com `client_secret`) ou públicos (PKCE). Testado cadastrando um client `client_credentials` e um client `authorization_code`, ambos usados com sucesso nos fluxos de token.

## 11. Próximos passos sugeridos

- Adicionar MFA (TOTP) no fluxo de login.
- Suporte a login social (Google/GitHub) como *identity providers* federados.
- Deploy em Kubernetes com HPA baseado em CPU/latência do `/oauth/token`.
