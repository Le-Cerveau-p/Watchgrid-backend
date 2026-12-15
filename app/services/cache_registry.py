from functools import lru_cache

from ..config import get_settings
from .cache import Cache


@lru_cache(maxsize=1)
def get_cache() -> Cache:
    settings = get_settings()
    return Cache(settings.redis_url, settings.cache_ttl_seconds)
