from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "auth-service"
    env: str = "production"
    debug: bool = False

    database_url: str
    redis_url: str

    jwt_private_key_path: str
    jwt_public_key_path: str
    jwt_algorithm: str = "RS256"
    jwt_issuer: str = "auth-service"

    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 30
    auth_code_expire_seconds: int = 60

    rate_limit_login: str = "5/minute"
    cors_allowed_origins: str = "http://localhost:3000"  # csv de origens permitidas


settings = Settings()
