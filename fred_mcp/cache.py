"""Small in-process TTL cache."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Hashable


@dataclass(slots=True)
class CacheEntry:
    value: Any
    expires_at: float


class TTLCache:
    def __init__(self) -> None:
        self._items: dict[Hashable, CacheEntry] = {}

    def get(self, key: Hashable) -> tuple[bool, Any]:
        entry = self._items.get(key)
        if entry is None:
            return False, None
        if entry.expires_at <= time.time():
            self._items.pop(key, None)
            return False, None
        return True, entry.value

    def set(self, key: Hashable, value: Any, ttl_seconds: int) -> None:
        self._items[key] = CacheEntry(value=value, expires_at=time.time() + ttl_seconds)

    def clear(self) -> None:
        self._items.clear()
