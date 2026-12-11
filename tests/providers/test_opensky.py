from datetime import UTC, datetime

import httpx
import pytest
import respx

from overhead.core.geo import destination_point
from overhead.core.models import GeoPoint
from overhead.providers.base import BadResponseError, UnavailableError
from overhead.providers.opensky import (
    STATES_URL,
    TOKEN_URL,
    OpenSkySource,
    bounding_boxes,
    parse_state,
    parse_states,
)

pytestmark = pytest.mark.anyio
BOSTON = GeoPoint(42.365833, -71.061944)
T = 1796964337


def state(
    icao24: str = "abc123",
    callsign: str | None = "JBU470  ",
    *,
    lat: float | None = 42.5,
    lon: float | None = -70.9,
    baro: float | None = 3000.0,
    geo: float | None = 3100.0,
    on_ground: bool = False,
    track: float | None = 211.0,
    time_position: int | None = T - 3,
) -> list[object]:
    # Index order from the OpenSky REST docs; 17 fields (no category).
    return [
        icao24,
        callsign,
        "United States",
        time_position,
        T,
        lon,
        lat,
        baro,
        on_ground,
        120.0,
        track,
        0.0,
        None,
        geo,
        "1234",
        False,
        0,
    ]


def test_parse_state_prefers_geometric_altitude() -> None:
    a = parse_state(state(), T)
    assert a is not None
    assert (a.hex, a.callsign, a.altitude_m, a.track_deg) == ("abc123", "JBU470", 3100.0, 211.0)
    assert a.position_age_s == 3


def test_parse_state_keeps_unknowns_as_none() -> None:
    a = parse_state(state(callsign="        ", geo=None, baro=None, track=None), T)
    assert a is not None
    assert a.callsign is None
    assert a.altitude_m is None
    assert a.track_deg is None  # not silently 0 = "due north"


def test_parse_state_zero_altitude_is_not_missing() -> None:
    a = parse_state(state(geo=None, baro=0.0), T)
    assert a is not None
    assert a.altitude_m == 0.0


def test_parse_state_rejects_rows_without_position() -> None:
    assert parse_state(state(lat=None), T) is None
    assert parse_state(["short"], T) is None


def test_parse_states_handles_null_states() -> None:
    aircraft, skipped, when = parse_states({"time": T, "states": None})
    assert (aircraft, skipped) == ([], 0)
    assert when == datetime.fromtimestamp(T, tz=UTC)
    with pytest.raises(BadResponseError):
        parse_states({"states": []})


def test_bounding_box_contains_circle() -> None:
    [(south, west, north, east)] = bounding_boxes(BOSTON, 35.0)
    for bearing in range(0, 360, 15):
        p = destination_point(BOSTON, bearing, 35.0)
        assert south - 1e-9 <= p.lat <= north + 1e-9
        assert west - 1e-9 <= p.lon <= east + 1e-9
    assert (north - south) * (east - west) < 25  # stays in the 1-credit tier


def test_bounding_box_splits_at_antimeridian() -> None:
    boxes = bounding_boxes(GeoPoint(-17.7, 179.9), 50.0)
    assert len(boxes) == 2
    assert {b[3] for b in boxes} >= {180.0}
    assert {b[1] for b in boxes} >= {-180.0}


def test_bounding_box_near_pole_spans_all_longitudes() -> None:
    [(south, west, north, east)] = bounding_boxes(GeoPoint(89.9, 0.0), 50.0)
    assert (west, east, north) == (-180.0, 180.0, 90.0)
    assert south < 89.9


@respx.mock
async def test_anonymous_request_has_no_auth(client: httpx.AsyncClient) -> None:
    route = respx.get(STATES_URL).respond(200, json={"time": T, "states": [state()]})
    snapshot = await OpenSkySource(client).nearby(BOSTON, 35.0)
    assert "authorization" not in route.calls.last.request.headers
    assert len(snapshot.aircraft) == 1
    assert route.calls.last.request.url.params["lamin"]


@respx.mock
async def test_token_is_fetched_once_and_reused(client: httpx.AsyncClient) -> None:
    token = respx.post(TOKEN_URL).respond(200, json={"access_token": "t1", "expires_in": 1800})
    states = respx.get(STATES_URL).respond(200, json={"time": T, "states": []})
    source = OpenSkySource(client, client_id="id", client_secret="secret")  # noqa: S106
    await source.nearby(BOSTON, 10.0)
    await source.nearby(BOSTON, 10.0)
    assert token.call_count == 1
    assert states.calls.last.request.headers["authorization"] == "Bearer t1"
    form = token.calls.last.request.content.decode()
    assert "grant_type=client_credentials" in form


@respx.mock
async def test_expired_token_is_refreshed(client: httpx.AsyncClient) -> None:
    now = [0.0]
    token = respx.post(TOKEN_URL).mock(
        side_effect=[
            httpx.Response(200, json={"access_token": "t1", "expires_in": 1800}),
            httpx.Response(200, json={"access_token": "t2", "expires_in": 1800}),
        ]
    )
    states = respx.get(STATES_URL).respond(200, json={"time": T, "states": []})
    source = OpenSkySource(client, client_id="id", client_secret="s", clock=lambda: now[0])  # noqa: S106
    await source.nearby(BOSTON, 10.0)
    now[0] = 1800.0  # past expiry minus the refresh margin
    await source.nearby(BOSTON, 10.0)
    assert token.call_count == 2
    assert states.calls.last.request.headers["authorization"] == "Bearer t2"


@respx.mock
async def test_rejected_token_is_replaced_once(client: httpx.AsyncClient) -> None:
    respx.post(TOKEN_URL).mock(
        side_effect=[
            httpx.Response(200, json={"access_token": "old", "expires_in": 1800}),
            httpx.Response(200, json={"access_token": "new", "expires_in": 1800}),
        ]
    )
    states = respx.get(STATES_URL).mock(
        side_effect=[httpx.Response(401), httpx.Response(200, json={"time": T, "states": []})]
    )
    await OpenSkySource(client, client_id="id", client_secret="s").nearby(BOSTON, 10.0)  # noqa: S106
    assert states.calls.last.request.headers["authorization"] == "Bearer new"


@respx.mock
async def test_bad_credentials_are_unavailable(client: httpx.AsyncClient) -> None:
    respx.post(TOKEN_URL).respond(401, json={"error": "invalid_client"})
    with pytest.raises(UnavailableError, match="token request failed"):
        await OpenSkySource(client, client_id="id", client_secret="bad").nearby(BOSTON, 10.0)  # noqa: S106
