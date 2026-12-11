from datetime import UTC, datetime

import httpx
import pytest
import respx

from overhead.core.models import GeoPoint
from overhead.providers.base import BadResponseError, RateLimitedError, UnavailableError
from overhead.providers.readsb import (
    ReadsbSource,
    adsb_fi_url,
    adsb_lol_url,
    parse_aircraft,
    parse_snapshot,
)

pytestmark = pytest.mark.anyio

BOSTON = GeoPoint(42.365833, -71.061944)
NOW_MS = 1796965406500

# Shapes as returned by adsb.lol on 2026-12-11, trimmed and with made-up identities.
AIRBORNE = {
    "hex": "A1B2C3",
    "flight": "JBU470  ",
    "r": "N123JB",
    "t": "A320",
    "lat": 42.5,
    "lon": -70.9,
    "alt_baro": 10000,
    "alt_geom": 10325,
    "gs": 280.5,
    "track": 211.3,
    "seen_pos": 0.7,
    "seen": 0.1,
}
ON_GROUND = {
    "hex": "a3a8c0",
    "flight": "DAL2646 ",
    "lat": 42.365,
    "lon": -71.024,
    "alt_baro": "ground",
    "gs": 0.1,
    "true_heading": 253.12,
    "seen_pos": 0.74,
}
BARO_ONLY = {
    "hex": "abcdef",
    "lat": 42.4,
    "lon": -71.1,
    "alt_baro": 3500,
    "track": None,
    "true_heading": 90.0,
    "seen": 4.0,
}
NO_POSITION = {"hex": "c0ffee", "flight": "UAL90", "alt_baro": 35000, "seen": 1.0}


def payload(*rows: object) -> dict[str, object]:
    return {
        "ac": list(rows),
        "now": NOW_MS,
        "total": len(rows),
        "msg": "No error",
        "ctime": NOW_MS,
        "ptime": 1,
    }


def test_parse_airborne_converts_units() -> None:
    a = parse_aircraft(AIRBORNE)
    assert a is not None
    assert a.hex == "a1b2c3"
    assert a.callsign == "JBU470"
    assert a.altitude_m == pytest.approx(10325 * 0.3048)  # GNSS altitude preferred
    assert a.ground_speed_mps == pytest.approx(280.5 * 0.514444)
    assert a.track_deg == 211.3
    assert a.position_age_s == 0.7
    assert (a.registration, a.type_code) == ("N123JB", "A320")
    assert not a.on_ground


def test_parse_ground_has_no_altitude() -> None:
    a = parse_aircraft(ON_GROUND)
    assert a is not None
    assert a.on_ground
    assert a.altitude_m is None
    assert a.track_deg == 253.12  # falls back to heading when track is missing


def test_parse_barometric_fallback_and_missing_callsign() -> None:
    a = parse_aircraft(BARO_ONLY)
    assert a is not None
    assert a.altitude_m == pytest.approx(3500 * 0.3048)
    assert a.callsign is None
    assert a.position_age_s == 4.0


@pytest.mark.parametrize(
    "row",
    [
        NO_POSITION,
        {"lat": 1.0, "lon": 2.0},  # no hex
        {"hex": "x", "lat": "42", "lon": -71.0},  # string latitude
        {"hex": "x", "lat": True, "lon": -71.0},
        "not a dict",
    ],
)
def test_parse_rejects_rows_without_usable_position(row: object) -> None:
    assert parse_aircraft(row) is None


def test_parse_snapshot_counts_skipped_rows() -> None:
    snapshot = parse_snapshot(payload(AIRBORNE, ON_GROUND, NO_POSITION), source="adsb.lol")
    assert [a.hex for a in snapshot.aircraft] == ["a1b2c3", "a3a8c0"]
    assert snapshot.skipped == 1
    assert snapshot.data_time == datetime.fromtimestamp(NOW_MS / 1000, tz=UTC)


@pytest.mark.parametrize("bad", [[], {"ac": []}, {"now": 1}, {"ac": "x", "now": 1}])
def test_parse_snapshot_rejects_bad_shapes(bad: object) -> None:
    with pytest.raises(BadResponseError):
        parse_snapshot(bad, source="adsb.lol")


def test_urls() -> None:
    assert adsb_lol_url(BOSTON, 19) == "https://api.adsb.lol/v2/point/42.3658/-71.0619/19"
    assert adsb_fi_url(BOSTON, 19) == (
        "https://opendata.adsb.fi/api/v3/lat/42.3658/lon/-71.0619/dist/19"
    )


@respx.mock
async def test_nearby_requests_radius_in_nautical_miles(client: httpx.AsyncClient) -> None:
    route = respx.get("https://api.adsb.lol/v2/point/42.3658/-71.0619/19").respond(
        200, json=payload(AIRBORNE)
    )
    source = ReadsbSource("adsb.lol", client, adsb_lol_url, headers={"x-api-key": "k"})
    snapshot = await source.nearby(BOSTON, 35.0)  # 35 km = 18.9 nm, rounded up
    assert route.called
    assert route.calls.last.request.headers["x-api-key"] == "k"
    assert snapshot.source == "adsb.lol"
    assert len(snapshot.aircraft) == 1


@respx.mock
async def test_nearby_caps_radius(client: httpx.AsyncClient) -> None:
    route = respx.get(url__regex=r".*/dist/250$").respond(200, json=payload())
    await ReadsbSource("adsb.fi", client, adsb_fi_url).nearby(BOSTON, 900.0)
    assert route.called


@respx.mock
async def test_nearby_errors_are_typed(client: httpx.AsyncClient) -> None:
    source = ReadsbSource("adsb.lol", client, adsb_lol_url)
    respx.get(url__startswith="https://api.adsb.lol/").respond(500)
    with pytest.raises(UnavailableError, match="HTTP 500"):
        await source.nearby(BOSTON, 10.0)

    respx.get(url__startswith="https://api.adsb.lol/").respond(200, text="<html>")
    with pytest.raises(BadResponseError):
        await source.nearby(BOSTON, 10.0)

    respx.get(url__startswith="https://api.adsb.lol/").respond(429, text="rate limit exceeded")
    with pytest.raises(RateLimitedError):
        await source.nearby(BOSTON, 10.0)
