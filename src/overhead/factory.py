"""Builds a SkyService from Settings. The only place that knows every concrete source."""

from __future__ import annotations

import httpx

from overhead.cache import CachedRouteSource, TTLCache
from overhead.core.models import Route
from overhead.data import load_airlines, load_airports
from overhead.providers.adsbdb import AdsbdbRouteSource
from overhead.providers.base import PositionSource
from overhead.providers.demo import DemoPositionSource, DemoRouteSource
from overhead.providers.http import make_client
from overhead.providers.opensky import OpenSkySource
from overhead.providers.readsb import ReadsbSource, adsb_fi_url, adsb_lol_url
from overhead.service import SkyService
from overhead.settings import PositionSourceName, Settings


def build_client(settings: Settings) -> httpx.AsyncClient:
    return make_client(timeout_s=settings.http_timeout_s, user_agent=settings.user_agent)


def build_service(settings: Settings, client: httpx.AsyncClient) -> SkyService:
    route_cache: TTLCache[str, Route | None] = TTLCache(
        ttl_s=settings.route_cache_ttl_s, negative_ttl_s=settings.route_cache_miss_ttl_s
    )
    return SkyService(
        positions=[_position_source(name, settings, client) for name in settings.position_sources],
        routes=[CachedRouteSource(AdsbdbRouteSource(client), route_cache)],
        airports=load_airports(),
        airlines=load_airlines(),
        demo_positions=DemoPositionSource() if settings.demo_fallback else None,
        demo_routes=[DemoRouteSource()],
        max_concurrent_lookups=settings.max_concurrent_lookups,
        route_lookup_budget_s=settings.route_lookup_budget_s,
    )


def _position_source(
    name: PositionSourceName, settings: Settings, client: httpx.AsyncClient
) -> PositionSource:
    match name:
        case PositionSourceName.ADSB_LOL:
            key = settings.adsblol_api_key
            headers = {"x-api-key": key.get_secret_value()} if key else None
            return ReadsbSource("adsb.lol", client, adsb_lol_url, headers=headers)
        case PositionSourceName.ADSB_FI:
            return ReadsbSource("adsb.fi", client, adsb_fi_url)
        case PositionSourceName.OPENSKY:
            secret = settings.opensky_client_secret
            return OpenSkySource(
                client,
                client_id=settings.opensky_client_id,
                client_secret=secret.get_secret_value() if secret else None,
            )
