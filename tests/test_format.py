import pytest

from overhead.core.models import Airline, Airport, Route, Sighting
from overhead.format import (
    Units,
    altitude,
    distance,
    flight_name,
    place,
    route_text,
    where_in_sky,
)
from tests.fakes import BOS, JFK, plane


@pytest.mark.parametrize(
    ("metres", "units", "expected"),
    [
        (3000.0, Units.IMPERIAL, "9,800 ft"),
        (10668.0, Units.IMPERIAL, "35,000 ft"),
        (3000.0, Units.METRIC, "3,000 m"),
        (947.0, Units.METRIC, "950 m"),
        (None, Units.METRIC, "altitude unknown"),
    ],
)
def test_altitude(metres: float | None, units: Units, expected: str) -> None:
    assert altitude(metres, units) == expected


@pytest.mark.parametrize(
    ("km", "units", "expected"),
    [
        (13.2, Units.IMPERIAL, "8.2 mi"),
        (13.2, Units.METRIC, "13 km"),
        (9.94, Units.METRIC, "9.9 km"),
        (35, Units.METRIC, "35 km"),
    ],
)
def test_distance(km: float, units: Units, expected: str) -> None:
    assert distance(km, units) == expected


def test_where_in_sky() -> None:
    assert where_in_sky(44.0, 12.4) == "NE, 12° above horizon"
    assert where_in_sky(44.0, None) == "NE"
    assert where_in_sky(200.0, 87.0) == "almost straight up"


def test_place_prefers_city() -> None:
    assert place(BOS) == "Boston"
    assert place(Airport("KXYZ", None, "Somewhere Field")) == "Somewhere Field"
    assert place(Airport("KXYZ", None, "")) == "KXYZ"


def test_route_text() -> None:
    assert route_text(None) == "Route unknown"
    assert route_text(Route(BOS, JFK, "t", plausible=True)) == "Boston → New York"
    assert route_text(Route(BOS, JFK, "t", plausible=False)) == "Boston → New York (unconfirmed)"


def sighting(callsign: str | None, airline: Airline | None = None) -> Sighting:
    return Sighting(plane(callsign), 1.0, 0.0, 45.0, airline=airline)


def test_flight_name() -> None:
    assert flight_name(sighting("JBU470", Airline("JBU", "JetBlue Airways"))) == (
        "JetBlue Airways · JBU470"
    )
    assert flight_name(sighting("ZZZ1")) == "ZZZ1"
    assert flight_name(sighting(None)) == "ABCDEF"
