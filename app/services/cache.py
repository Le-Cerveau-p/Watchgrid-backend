from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any


@dataclass
class _MemoryEntry:
    value: str
    expires_at: float


class MemoryCache:
    """Small TTL cache used locally and as a Redis outage fallback."""

    def __init__(self, default_ttl: int = 300):
        self.default_ttl = default_ttl
        self._items: dict[str, _MemoryEntry] = {}

    def get(self, key: str) -> str | None:
        entry = self._items.get(key)
        if entry is None:
            return None
        if entry.expires_at <= time.monotonic():
            self._items.pop(key, None)
            return None
        return entry.value

    def set(self, key: str, value: str, ttl: int | None = None) -> None:
        self._items[key] = _MemoryEntry(value, time.monotonic() + (self.default_ttl if ttl is None else ttl))

    def delete(self, key: str) -> None:
        self._items.pop(key, None)

    def get_json(self, key: str) -> Any | None:
        value = self.get(key)
        return json.loads(value) if value is not None else None

    def set_json(self, key: str, value: Any, ttl: int | None = None) -> None:
        self.set(key, json.dumps(value), ttl)

    def clear(self) -> None:
        self._items.clear()

    def delete_prefix(self, prefix: str) -> None:
        for key in list(self._items):
            if key.startswith(prefix):
                self._items.pop(key, None)


class Cache:
    def __init__(self, redis_url: str | None = None, default_ttl: int = 300):
        self.fallback = MemoryCache(default_ttl)
        self.client = None
        if redis_url:
            try:
                import redis

                client = redis.Redis.from_url(redis_url, decode_responses=True, socket_connect_timeout=0.2)
                client.ping()
                self.client = client
            except Exception:
                self.client = None

    def get(self, key: str) -> str | None:
        if self.client is not None:
            try:
                return self.client.get(key)
            except Exception:
                self.client = None
        return self.fallback.get(key)

    def set(self, key: str, value: str, ttl: int = 300) -> None:
        if self.client is not None:
            try:
                self.client.setex(key, ttl, value)
                return
            except Exception:
                self.client = None
        self.fallback.set(key, value, ttl)

    def delete(self, key: str) -> None:
        if self.client is not None:
            try:
                self.client.delete(key)
            except Exception:
                self.client = None
        self.fallback.delete(key)

    def get_json(self, key: str) -> Any | None:
        value = self.get(key)
        return json.loads(value) if value is not None else None

    def set_json(self, key: str, value: Any, ttl: int = 300) -> None:
        self.set(key, json.dumps(value), ttl)

    def clear(self) -> None:
        self.fallback.clear()

    def delete_prefix(self, prefix: str) -> None:
        if self.client is not None:
            try:
                keys = list(self.client.scan_iter(match=f"{prefix}*"))
                if keys:
                    self.client.delete(*keys)
            except Exception:
                self.client = None
        self.fallback.delete_prefix(prefix)
