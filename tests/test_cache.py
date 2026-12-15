from __future__ import annotations

import time

from app.services.cache import Cache, MemoryCache


def test_memory_cache_hit_miss_and_expiration():
    cache = MemoryCache()

    assert cache.get("missing") is None
    cache.set("movie", "cached", ttl=0.01)
    assert cache.get("movie") == "cached"
    time.sleep(0.02)
    assert cache.get("movie") is None


def test_cache_json_round_trip_and_invalidation():
    cache = Cache()
    cache.set_json("recommendations", [{"movie_id": 1}], ttl=10)

    assert cache.get_json("recommendations") == [{"movie_id": 1}]
    cache.delete("recommendations")
    assert cache.get_json("recommendations") is None


def test_cache_falls_back_when_redis_is_unavailable():
    cache = Cache("redis://127.0.0.1:1", default_ttl=10)
    cache.set("fallback", "available")

    assert cache.get("fallback") == "available"
