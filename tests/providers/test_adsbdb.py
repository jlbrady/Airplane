import httpx
import pytest
import respx

from overhead.core.models import GeoPoint
from overhead.providers.adsbdb import AdsbdbRouteSource, parse_route
from overhead.providers.base import BadResponseError, UnavailableError

pytestmark = pytest.mark.anyio


def airport(
    icao: str, iata: str, name: str, city: str, *, lat: float, lon: float
) -> dict[str, object]:
    return {
        "country_iso_name": "US",
        "country_name": "United States",
        "elevation": 20,
        "iata_code": iata,
        "icao_code": icao,
        "latitude": lat,
        "longitude": lon,
        "municipality": city,
        "name": name,
    }


# The documented response shape, with hand-written values (adsbdb's route data may not
# be copied, so no real responses are stored in this repository).
FOUND = {
    "response": {
        "flightroute": {
            "callsign": "TST123",
            "callsign_icao": "TST123",
            "callsign_iata": "TS123",
            "airline": {
                "name": "Test Air",
                "icao": "TST",
                "iata": "TS",
                "country": "US",
                "country_iso": "US",
                "callsign": "TESTER",
            },
            "origin": airport("KBOS", "BOS", "Logan", "Boston", lat=42.36, lon=-71.01),
            "destination": airport("KATL", "ATL", "Hartsfield", "Atlanta", lat=33.64, lon=-84.43),
        }
    }
}
URL = "https://api.adsbdb.com/v0/callsign/TST123"


def test_parse_route() -> None:
    route = parse_route(FOUND)
    assert route is not None
    assert (route.origin.code, route.destination.code) == ("BOS", "ATL")
    assert (route.origin.city, route.destination.city) == ("Boston", "Atlanta")
    assert route.origin.position == GeoPoint(42.36, -71.01)
    assert route.airline is not None
    assert route.airline.name == "Test Air"
    assert route.source == "adsbdb"


def test_parse_route_without_destination_is_none() -> None:
    partial = {
        "response": {"flightroute": {"origin": airport("KBOS", "BOS", "", "", lat=0, lon=0)}}
    }
    assert parse_route(partial) is None


@pytest.mark.parametrize("bad", [{}, {"response": "unknown callsign"}, [], None])
def test_parse_route_rejects_unexpected_shapes(bad: object) -> None:
    with pytest.raises(BadResponseError):
        parse_route(bad)


@respx.mock
async def test_route_for_found(client: httpx.AsyncClient) -> None:
    respx.get(URL).respond(200, json=FOUND)
    route = await AdsbdbRouteSource(client).route_for(" tst123 ")
    assert route is not None
    assert route.destination.icao == "KATL"


@respx.mock
async def test_unknown_callsign_is_none(client: httpx.AsyncClient) -> None:
    respx.get(URL).respond(404, json={"response": "unknown callsign"})
    assert await AdsbdbRouteSource(client).route_for("TST123") is None


@respx.mock
async def test_invalid_callsign_makes_no_request(client: httpx.AsyncClient) -> None:
    route = respx.route().respond(200)
    source = AdsbdbRouteSource(client)
    assert await source.route_for("") is None
    assert await source.route_for("../admin") is None
    assert await source.route_for("TOOLONGCALLSIGN") is None
    assert not route.called


@respx.mock
async def test_server_error_is_unavailable(client: httpx.AsyncClient) -> None:
    respx.get(URL).respond(500)
    with pytest.raises(UnavailableError):
        await AdsbdbRouteSource(client).route_for("TST123")
