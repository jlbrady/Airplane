import asyncio

import pytest

from overhead.cache import CachedRouteSource, TTLCache
from overhead.core.models import Airport, Route

pytestmark = pytest.mark.anyio


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


class Loader:
    def __init__(self, value: object = "v") -> None:
        self.calls = 0
        self.value = value

    async def __call__(self) -> object:
        self.calls += 1
        await asyncio.sleep(0)
        return self.value


async def test_hit_within_ttl_and_reload_after() -> None:
    clock, load = Clock(), Loader()
    cache: TTLCache[str, object] = TTLCache(ttl_s=10, clock=clock)
    assert await cache.get_or_load("k", load) == "v"
    clock.now = 9.9
    await cache.get_or_load("k", load)
    assert load.calls == 1
    clock.now = 10.0
    await cache.get_or_load("k", load)
    assert load.calls == 2


async def test_none_uses_negative_ttl() -> None:
    clock, load = Clock(), Loader(value=None)
    cache: TTLCache[str, object] = TTLCache(ttl_s=100, negative_ttl_s=5, clock=clock)
    await cache.get_or_load("k", load)
    clock.now = 4
    await cache.get_or_load("k", load)
    assert load.calls == 1
    clock.now = 5
    await cache.get_or_load("k", load)
    assert load.calls == 2


async def test_concurrent_misses_share_one_load() -> None:
    load = Loader()
    cache: TTLCache[str, object] = TTLCache(ttl_s=10)
    results = await asyncio.gather(*(cache.get_or_load("k", load) for _ in range(5)))
    assert results == ["v"] * 5
    assert load.calls == 1


async def test_errors_are_not_cached_and_reach_every_waiter() -> None:
    calls = 0

    async def failing() -> object:
        nonlocal calls
        calls += 1
        await asyncio.sleep(0)
        raise RuntimeError("upstream down")

    cache: TTLCache[str, object] = TTLCache(ttl_s=10)
    results = await asyncio.gather(
        cache.get_or_load("k", failing), cache.get_or_load("k", failing), return_exceptions=True
    )
    assert all(isinstance(r, RuntimeError) for r in results)
    assert calls == 1
    assert len(cache) == 0
    with pytest.raises(RuntimeError):
        await cache.get_or_load("k", failing)
    assert calls == 2


async def test_least_recently_used_entry_is_evicted() -> None:
    cache: TTLCache[str, object] = TTLCache(ttl_s=10, max_entries=2)
    a, b, c = Loader("a"), Loader("b"), Loader("c")
    await cache.get_or_load("a", a)
    await cache.get_or_load("b", b)
    await cache.get_or_load("a", a)  # touch a: b is now least recent
    await cache.get_or_load("c", c)
    await cache.get_or_load("a", a)
    await cache.get_or_load("b", b)
    assert (a.calls, b.calls, c.calls) == (1, 2, 1)


class CountingRoutes:
    name = "fake"

    def __init__(self) -> None:
        self.asked: list[str] = []

    async def route_for(self, callsign: str) -> Route | None:
        self.asked.append(callsign)
        return Route(Airport("KBOS", "BOS", ""), Airport("KATL", "ATL", ""), self.name)


async def test_cached_route_source_normalises_callsign() -> None:
    inner = CountingRoutes()
    source = CachedRouteSource(inner, TTLCache(ttl_s=60))
    first = await source.route_for("dal123 ")
    second = await source.route_for("DAL123")
    assert first is second
    assert inner.asked == ["DAL123"]
    assert source.name == "fake"
