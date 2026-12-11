import json
from importlib import resources

import pytest

from overhead.core.models import GeoPoint, SourceKind
from overhead.data import load_airlines, load_airports
from overhead.providers.demo import DemoPositionSource, DemoRouteSource

pytestmark = pytest.mark.anyio


def test_airports_are_keyed_by_icao_and_iata() -> None:
    airports = load_airports()
    assert airports["KBOS"] is airports["BOS"]
    assert airports["KBOS"].city == "Boston"
    assert airports["KBOS"].position is not None
    assert len(airports) > 5000


def test_airlines_are_keyed_by_icao() -> None:
    airlines = load_airlines()
    assert airlines["DAL"].name == "Delta Air Lines"
    assert airlines["JBU"].iata == "B6"


async def test_demo_positions_are_labelled_demo() -> None:
    source = DemoPositionSource()
    snapshot = await source.nearby(GeoPoint(0, 0), 10.0)
    assert snapshot.kind is SourceKind.DEMO
    assert snapshot.aircraft
    assert source.center == GeoPoint(42.365833, -71.061944)


async def test_demo_routes_resolve_airports() -> None:
    routes = json.loads(
        resources.files("overhead.data").joinpath("demo", "routes.json").read_text()
    )["routes"]
    callsign = next(iter(routes))
    route = await DemoRouteSource().route_for(callsign)
    assert route is not None
    assert route.origin.icao == routes[callsign]["origin"]
    assert route.origin.city
    assert await DemoRouteSource().route_for("NOPE1") is None
