from slowapi import Limiter
from slowapi.util import get_remote_address

from api.core.config import settings

# In-memory storage keeps the default deployment dependency-free.
# Multi-instance deployments need a shared storage backend for a global limit.
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=[settings.RATE_LIMIT_DEFAULT],
    headers_enabled=True,
)
