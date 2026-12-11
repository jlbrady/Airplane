import pytest

from overhead.core.models import Airline, Airport, GeoPoint, Route
from overhead.core.routes import (
    airline_designator,
    check_plausibility,
    choose_route,
    fill_airport,
    fill_route,
    find_airline,
    is_plausible,
)

BOS = Airport("KBOS", "BOS", "Logan International", "Boston", "US", GeoPoint(42.3656, -71.0096))
PVD = Airport("KPVD", "PVD", "T. F. Green", "Providence", "US", GeoPoint(41.7240, -71.4282))
ATL = Airport("KATL", "ATL", "Hartsfield-Jackson", "Atlanta", "US", GeoPoint(33.6367, -84.4281))
JFK = Airport("KJFK", "JFK", "John F. Kennedy", "New York", "US", GeoPoint(40.6398, -73.7789))
UNKNOWN = Airport(None, None, "")


def route(origin: Airport, destination: Airport, source: str = "test") -> Route:
    return Route(origin=origin, destination=destination, source=source)


# --- merge rule -------------------------------------------------------------


def test_choose_route_takes_first_complete_candidate() -> None:
    first = route(BOS, ATL, "primary")
    second = route(PVD, JFK, "secondary")
    assert choose_route([first, second]) is first


def test_choose_route_skips_missing_and_partial_candidates() -> None:
    partial = route(BOS, UNKNOWN, "primary")
    complete = route(PVD, ATL, "secondary")
    chosen = choose_route([None, partial, complete])
    assert chosen is complete


def test_choose_route_never_mixes_sources() -> None:
    # Primary knows only the origin, secondary has a full route: the result is the
    # secondary route as-is, not BOS from one source and ATL from the other.
    chosen = choose_route([route(BOS, UNKNOWN, "a"), route(PVD, ATL, "b")])
    assert chosen is not None
    assert (chosen.origin.code, chosen.destination.code, chosen.source) == ("PVD", "ATL", "b")


def test_choose_route_accepts_iata_only_airports() -> None:
    iata_only = route(Airport(None, "BOS", ""), Airport(None, "ATL", ""))
    assert choose_route([iata_only]) is iata_only


def test_choose_route_none_when_nothing_complete() -> None:
    assert choose_route([]) is None
    assert choose_route([None, route(UNKNOWN, ATL)]) is None


# --- airlines ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("callsign", "expected"),
    [
        ("DAL2646", "DAL"),
        ("DAL2646 ", "DAL"),
        ("dal2646", "DAL"),
        ("JBU1942A", "JBU"),
        ("UAL90", "UAL"),
        ("N824AH", None),  # registration used as a callsign
        ("GBARL", None),
        ("ABC", None),
        ("", None),
        (None, None),
    ],
)
def test_airline_designator(callsign: str | None, expected: str | None) -> None:
    assert airline_designator(callsign) == expected


def test_find_airline() -> None:
    airlines = {"DAL": Airline("DAL", "Delta Air Lines", "DL")}
    assert find_airline("DAL2646", airlines) == airlines["DAL"]
    assert find_airline("AAL1", airlines) is None
    assert find_airline("N824AH", airlines) is None


# --- filling names ----------------------------------------------------------

DIRECTORY = {"KBOS": BOS, "BOS": BOS, "KATL": ATL, "ATL": ATL}


def test_fill_airport_by_icao_adds_missing_details() -> None:
    filled = fill_airport(Airport("KBOS", None, ""), DIRECTORY)
    assert filled == BOS


def test_fill_airport_by_iata() -> None:
    filled = fill_airport(Airport(None, "atl", ""), DIRECTORY)
    assert (filled.icao, filled.city) == ("KATL", "Atlanta")


def test_fill_airport_keeps_source_values() -> None:
    given = Airport("KBOS", "BOS", "Boston Logan", city="East Boston")
    filled = fill_airport(given, DIRECTORY)
    assert (filled.name, filled.city) == ("Boston Logan", "East Boston")
    assert filled.position == BOS.position


def test_fill_airport_unknown_code_unchanged() -> None:
    given = Airport("ZZZZ", None, "Nowhere")
    assert fill_airport(given, DIRECTORY) is given


def test_fill_route_fills_both_ends() -> None:
    filled = fill_route(route(Airport("KBOS", None, ""), Airport(None, "ATL", "")), DIRECTORY)
    assert (filled.origin.city, filled.destination.city) == ("Boston", "Atlanta")


# --- plausibility -----------------------------------------------------------


def test_stale_route_is_implausible() -> None:
    # Seen live: DAL2646 parked at Boston while the callsign database said PVD -> ATL.
    assert is_plausible(route(PVD, ATL), BOS.position or GeoPoint(0, 0)) is False


def test_plane_on_the_way_is_plausible() -> None:
    midway = GeoPoint(37.9, -78.0)  # near the PVD-ATL great circle
    assert is_plausible(route(PVD, ATL), midway) is True


def test_plane_climbing_out_near_origin_is_plausible() -> None:
    # 25 km from Logan, off to the side, as on a departure turn.
    assert is_plausible(route(BOS, ATL), GeoPoint(42.55, -71.0)) is True


def test_short_route_gets_minimum_allowance() -> None:
    # BOS-PVD is ~70 km; a plane 25 km off the line is still within the 60 km slack.
    assert is_plausible(route(BOS, PVD), GeoPoint(42.1, -71.0)) is True


def test_plane_well_past_destination_is_implausible() -> None:
    # 150 km beyond Atlanta, still on the extended line.
    assert is_plausible(route(PVD, ATL), GeoPoint(32.9, -85.8)) is False


def test_plane_far_off_track_on_long_route_is_implausible() -> None:
    # Halfway between JFK and ATL latitude-wise but out over the Atlantic.
    assert is_plausible(route(JFK, ATL), GeoPoint(36.5, -71.0)) is False


def test_plausibility_unknown_without_airport_positions() -> None:
    no_position = Airport("KXXX", None, "")
    assert is_plausible(route(no_position, ATL), GeoPoint(40, -75)) is None


def test_check_plausibility_sets_flag() -> None:
    checked = check_plausibility(route(PVD, ATL), GeoPoint(42.36, -71.01))
    assert checked.plausible is False
