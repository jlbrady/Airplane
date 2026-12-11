"""A small in-memory TTL cache for async lookups.

On Vercel each function instance has its own memory and instances come and go, so this
is a bonus that saves repeat lookups within a warm instance. Correctness never depends
on it; the CDN in front of the API is the cache that matters.
"""

from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable, Hashable

from overhead.core.models import GeoPoint, Route
from overhead.providers.base import PositionSnapshot, PositionSource, RouteSource


class TTLCache[K: Hashable, V]:
    """Caches values for ``ttl_s`` (``None`` results for ``negative_ttl_s``).

    Concurrent requests for the same missing key share one load. Exceptions are never
    cached. The least recently used entry is dropped beyond ``max_entries``.
    """

    def __init__(
        self,
        *,
        ttl_s: float,
        negative_ttl_s: float | None = None,
        max_entries: int = 2048,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ttl_s = ttl_s
        self._negative_ttl_s = ttl_s if negative_ttl_s is None else negative_ttl_s
        self._max_entries = max_entries
        self._clock = clock
        self._entries: OrderedDict[K, tuple[float, V]] = OrderedDict()
        self._in_flight: dict[K, asyncio.Future[V]] = {}

    def __len__(self) -> int:
        return len(self._entries)

    async def get_or_load(self, key: K, load: Callable[[], Awaitable[V]]) -> V:
        now = self._clock()
        entry = self._entries.get(key)
        if entry is not None:
            expires, value = entry
            if now < expires:
                self._entries.move_to_end(key)
                return value
            del self._entries[key]

        if (pending := self._in_flight.get(key)) is not None:
            return await asyncio.shield(pending)

        future: asyncio.Future[V] = asyncio.get_running_loop().create_future()
        self._in_flight[key] = future
        try:
            value = await load()
        except BaseException as exc:
            future.set_exception(exc)
            # Callers sharing this load see the error; nobody else needs to retrieve it.
            future.exception()
            raise
        else:
            future.set_result(value)
            ttl = self._negative_ttl_s if value is None else self._ttl_s
            self._entries[key] = (self._clock() + ttl, value)
            self._entries.move_to_end(key)
            while len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)
            return value
        finally:
            del self._in_flight[key]


class CachedRouteSource:
    """Wraps a RouteSource with a TTLCache keyed on the upper-case callsign."""

    def __init__(self, inner: RouteSource, cache: TTLCache[str, Route | None]) -> None:
        self._inner = inner
        self._cache = cache

    @property
    def name(self) -> str:
        return self._inner.name

    async def route_for(self, callsign: str) -> Route | None:
        key = callsign.strip().upper()
        return await self._cache.get_or_load(key, lambda: self._inner.route_for(key))


class CachedPositionSource:
    """Wraps a PositionSource with a short TTLCache keyed on the requested area.

    Errors are not cached, so a failed fetch is retried by the next request.
    """

    def __init__(self, inner: PositionSource, cache: TTLCache[AreaKey, PositionSnapshot]) -> None:
        self._inner = inner
        self._cache = cache

    @property
    def name(self) -> str:
        return self._inner.name

    async def nearby(self, center: GeoPoint, radius_km: float) -> PositionSnapshot:
        key = (center.lat, center.lon, radius_km)
        return await self._cache.get_or_load(key, lambda: self._inner.nearby(center, radius_km))


AreaKey = tuple[float, float, float]
