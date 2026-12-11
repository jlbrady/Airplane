from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
import respx
from fastapi import FastAPI

from overhead.api.app import cache_control, create_app
from overhead.core.models import GeoPoint, SourceKind
from overhead.factory import Services
from overhead.providers.base import RateLimitedError, UnavailableError
from overhead.providers.cdn_area import CdnAreaSource
from overhead.service import SkyService
from overhead.settings import Settings
from tests.fakes import AIRLINES, AIRPORTS, FakePositions, FakeRoutes, plane

pytestmark = pytest.mark.anyio

BOSTON_QUERY = {"lat": "42.37", "lon": "-71.06", "bearing": "20", "fov": "90", "radius_km": "35"}


def build(
    positions: list[FakePositions],
    *,
    demo: FakePositions | None = None,
    routes: FakeRoutes | None = None,
    area_sources: list[FakePositions] | None = None,
    web_dir: Path = Path("does-not-exist"),
) -> FastAPI:
    settings = Settings(_env_file=None, web_dir=web_dir)  # type: ignore[call-arg]
    sky = SkyService(
        positions=positions,
        routes=[routes] if routes else [],
        airports=AIRPORTS,
        airlines=AIRLINES,
        demo_positions=demo,
        demo_routes=[routes] if routes else [],
    )
    return create_app(settings, Services(sky=sky, area_sources=area_sources or positions))


@pytest.fixture
def app() -> FastAPI:
    feed = FakePositions("adsb.lol", [plane("JBU470"), plane("ACA763", bearing=200.0)])
    return build([feed], routes=FakeRoutes("adsbdb", {"JBU470": ("KBOS", "KJFK")}))


@pytest.fixture
async def api(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


async def get(app: FastAPI, path: str, params: dict[str, str]) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(path, params=params)


async def test_visible_returns_flights_with_cache_headers(api: httpx.AsyncClient) -> None:
    r = await api.get("/api/visible", params=BOSTON_QUERY)
    assert r.status_code == 200
    assert r.headers["cache-control"] == (
        "public, max-age=0, s-maxage=15, stale-while-revalidate=15"
    )
    body = r.json()
    assert body["view"] == {
        "lat": 42.37,
        "lon": -71.06,
        "bearing_deg": 20.0,
        "fov_deg": 90.0,
        "radius_km": 35.0,
    }
    [flight] = body["flights"]
    assert flight["callsign"] == "JBU470"
    assert flight["compass"] == "N"
    assert flight["airline"] == {"icao": "JBU", "iata": "B6", "name": "JetBlue Airways"}
    assert flight["route"]["origin"]["city"] == "Boston"
    assert flight["route"]["destination"]["code"] == "JFK"
    assert flight["route"]["plausible"] is True
    assert 0 < flight["elevation_deg"] < 90
    assert body["diagnostics"]["outside_view"] == 1
    assert body["message"] is None
    assert body["data"]["kind"] == "live"
    assert body["data"]["source"] == "adsb.lol"


async def test_empty_result_explains_why() -> None:
    app = build([FakePositions("adsb.lol", [plane("ACA763", bearing=200.0)])])
    body = (await get(app, "/api/visible", BOSTON_QUERY)).json()
    assert body["flights"] == []
    assert body["message"].startswith("1 plane nearby, but it is outside your view.")


async def test_demo_fallback_is_labelled_and_cached_briefly() -> None:
    feed = FakePositions("adsb.lol", error=UnavailableError("adsb.lol", "blocked"))
    demo = FakePositions("Demo data", [plane("JBU470")], kind=SourceKind.DEMO)
    r = await get(build([feed], demo=demo), "/api/visible", BOSTON_QUERY)
    assert r.status_code == 200
    assert "s-maxage=5" in r.headers["cache-control"]
    data = r.json()["data"]
    assert data["kind"] == "demo"
    assert data["fallback_reason"].startswith("The live feed is not responding.")


async def test_rate_limited_without_demo_is_503_with_retry_after() -> None:
    feed = FakePositions("adsb.lol", error=RateLimitedError("adsb.lol", "429", 240))
    r = await get(build([feed]), "/api/visible", BOSTON_QUERY)
    assert r.status_code == 503
    assert r.headers["retry-after"] == "240"
    assert r.headers["cache-control"] == "no-store"
    assert r.json() == {
        "error": {
            "code": "rate_limited",
            "message": "Live flight data has reached its request limit. "
            "Try again in about 4 minutes.",
            "retry_after_s": 240,
        }
    }


async def test_unavailable_without_demo_is_503() -> None:
    feed = FakePositions("adsb.lol", error=UnavailableError("adsb.lol", "down"))
    r = await get(build([feed]), "/api/visible", BOSTON_QUERY)
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "upstream_unavailable"
    assert "retry-after" not in r.headers


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"lat": "95", "lon": "0"}, "lat"),
        ({"lat": "0", "lon": "-181"}, "lon"),
        ({"lat": "0", "lon": "0", "fov": "5"}, "fov"),
        ({"lat": "0", "lon": "0", "radius_km": "150"}, "radius_km"),
        ({"lat": "0", "lon": "0", "bearing": "-1"}, "bearing"),
        ({"lon": "0"}, "lat"),
        ({"lat": "north", "lon": "0"}, "lat"),
    ],
)
async def test_invalid_parameters_are_422(
    api: httpx.AsyncClient, params: dict[str, str], field: str
) -> None:
    r = await api.get("/api/visible", params=params)
    assert r.status_code == 422
    assert r.headers["cache-control"] == "no-store"
    error = r.json()["error"]
    assert error["code"] == "invalid_request"
    assert error["message"].startswith(f"{field}:")


async def test_bearing_360_means_north(api: httpx.AsyncClient) -> None:
    r = await api.get("/api/visible", params={**BOSTON_QUERY, "bearing": "360"})
    assert r.json()["view"]["bearing_deg"] == 0.0


async def test_area_returns_raw_aircraft_for_a_cell() -> None:
    feed = FakePositions("adsb.lol", [plane("JBU470"), plane("ACA763", bearing=200.0)])
    r = await get(build([feed]), "/api/area", {"lat": "42.4", "lon": "-71.1"})
    assert r.status_code == 200
    assert "s-maxage=15" in r.headers["cache-control"]
    body = r.json()
    assert (body["lat"], body["lon"], body["radius_km"], body["source"]) == (
        42.4,
        -71.1,
        110.0,
        "adsb.lol",
    )
    assert len(body["aircraft"]) == 2  # unfiltered: filtering happens per view
    assert feed.calls == [(GeoPoint(42.4, -71.1), 110.0)]


async def test_area_requires_a_cell_centre(api: httpx.AsyncClient) -> None:
    r = await api.get("/api/area", params={"lat": "42.37", "lon": "-71.1"})
    assert r.status_code == 422


async def test_area_rate_limit_is_429() -> None:
    feed = FakePositions("adsb.lol", error=RateLimitedError("adsb.lol", "429", 60))
    r = await get(build([feed]), "/api/area", {"lat": "42.4", "lon": "-71.1"})
    assert r.status_code == 429
    assert r.headers["retry-after"] == "60"


async def test_visible_fetches_the_shared_cell() -> None:
    feed = FakePositions("adsb.lol", [plane("JBU470")])
    await get(build([feed]), "/api/visible", BOSTON_QUERY)
    assert feed.calls == [(GeoPoint(42.4, -71.1), 110.0)]


@respx.mock
async def test_cdn_area_source_round_trips_through_area_endpoint() -> None:
    """/api/visible -> CDN -> /api/area -> upstream, simulated with respx."""
    feed = FakePositions("adsb.lol", [plane("JBU470")])
    area_app = build([feed])
    area_body = (await get(area_app, "/api/area", {"lat": "42.4", "lon": "-71.1"})).content
    respx.get("https://planes.example/api/area", params={"lat": "42.4", "lon": "-71.1"}).respond(
        200, content=area_body, headers={"content-type": "application/json"}
    )
    async with httpx.AsyncClient() as client:
        snapshot = await CdnAreaSource(client, "https://planes.example/").nearby(
            GeoPoint(42.4, -71.1), 110.0
        )
    assert snapshot.source == "adsb.lol"
    assert [a.callsign for a in snapshot.aircraft] == ["JBU470"]


@respx.mock
async def test_cdn_area_source_errors_fall_through() -> None:
    respx.get(url__startswith="https://planes.example/api/area").respond(429)
    async with httpx.AsyncClient() as client:
        source = CdnAreaSource(client, "https://planes.example")
        with pytest.raises(RateLimitedError):
            await source.nearby(GeoPoint(42.4, -71.1), 110.0)
        with pytest.raises(UnavailableError):
            await source.nearby(GeoPoint(42.37, -71.1), 110.0)  # not a cell centre


async def test_health(api: httpx.AsyncClient) -> None:
    r = await api.get("/api/health")
    assert r.json()["status"] == "ok"
    assert r.headers["cache-control"] == "no-store"


async def test_frontend_is_served_when_built(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("<!doctype html><title>Overhead</title>")
    app = build([FakePositions("adsb.lol")], web_dir=tmp_path)
    assert "Overhead" in (await get(app, "/", {})).text
    assert (await get(app, "/api/health", {})).json()["status"] == "ok"


async def test_unexpected_errors_are_clean_500s() -> None:
    class Broken(FakePositions):
        async def nearby(self, center: GeoPoint, radius_km: float) -> object:  # type: ignore[override]
            raise RuntimeError("bug")

    app = build([Broken("adsb.lol")])
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/api/visible", params=BOSTON_QUERY)
    assert r.status_code == 500
    assert r.json()["error"] == {
        "code": "internal_error",
        "message": "Something went wrong on our side.",
        "retry_after_s": None,
    }
    assert "bug" not in r.text


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [(15, "public, max-age=0, s-maxage=15, stale-while-revalidate=15"), (0, "no-store")],
)
def test_cache_control(seconds: int, expected: str) -> None:
    assert cache_control(seconds) == expected
