from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import settings

# storage_uri aponta para o Redis compartilhado — garante que o rate limit seja
# consistente entre múltiplas réplicas do auth-service, não apenas em memória local.
limiter = Limiter(key_func=get_remote_address, storage_uri=settings.redis_url)
