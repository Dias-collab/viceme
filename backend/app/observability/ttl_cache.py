from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from time import monotonic
from typing import Any, Callable, Generic, TypeVar


T = TypeVar("T")


@dataclass
class CacheResult(Generic[T]):
    value: T
    cache_hit: bool
    cache_key: str


class TTLCache(Generic[T]):
    def __init__(self, ttl_seconds: int = 300, max_size: int = 256):
        self.ttl_seconds = ttl_seconds
        self.max_size = max_size
        self._items: dict[str, tuple[float, T]] = {}

    def get_or_set(self, key: str, factory: Callable[[], T]) -> CacheResult[T]:
        now = monotonic()
        item = self._items.get(key)
        if item and now - item[0] <= self.ttl_seconds:
            return CacheResult(value=item[1], cache_hit=True, cache_key=key)
        value = factory()
        if len(self._items) >= self.max_size:
            oldest_key = min(self._items, key=lambda item_key: self._items[item_key][0])
            self._items.pop(oldest_key, None)
        self._items[key] = (now, value)
        return CacheResult(value=value, cache_hit=False, cache_key=key)

    def clear(self) -> None:
        self._items.clear()


def stable_cache_key(namespace: str, payload: Any) -> str:
    encoded = json.dumps(payload, sort_keys=True, default=str, ensure_ascii=True)
    digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()[:24]
    return f"{namespace}:{digest}"
