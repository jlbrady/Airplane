import pytest

from overhead.core.geo import (
    angular_difference_deg,
    destination_point,
    haversine_km,
    initial_bearing_deg,
    normalize_bearing,
)
from overhead.core.models import GeoPoint

BOSTON = GeoPoint(42.3601, -71.0589)
NEW_YORK = GeoPoint(40.7128, -74.0060)


def test_haversine_known_distance() -> None:
    assert haversine_km(BOSTON, NEW_YORK) == pytest.approx(306.1, abs=0.5)


def test_haversine_is_zero_for_same_point_and_symmetric() -> None:
    assert haversine_km(BOSTON, BOSTON) == 0.0
    assert haversine_km(BOSTON, NEW_YORK) == pytest.approx(haversine_km(NEW_YORK, BOSTON))


def test_haversine_across_antimeridian() -> None:
    # 0.2 degrees of longitude at the equator, not 359.8.
    assert haversine_km(GeoPoint(0, 179.9), GeoPoint(0, -179.9)) == pytest.approx(22.24, abs=0.01)


def test_haversine_high_latitude_longitude_degrees_shrink() -> None:
    # One degree of longitude at 70N is cos(70) * 111.2 km.
    assert haversine_km(GeoPoint(70, 0), GeoPoint(70, 1)) == pytest.approx(38.03, abs=0.05)


@pytest.mark.parametrize(
    ("target", "expected"),
    [
        (GeoPoint(1, 0), 0.0),
        (GeoPoint(0, 1), 90.0),
        (GeoPoint(-1, 0), 180.0),
        (GeoPoint(0, -1), 270.0),
    ],
)
def test_initial_bearing_cardinal_directions(target: GeoPoint, expected: float) -> None:
    assert initial_bearing_deg(GeoPoint(0, 0), target) == pytest.approx(expected)


def test_initial_bearing_across_antimeridian_is_east() -> None:
    assert initial_bearing_deg(GeoPoint(0, 179.9), GeoPoint(0, -179.9)) == pytest.approx(90.0)


def test_initial_bearing_high_latitude_follows_great_circle() -> None:
    # Due "east" along a parallel at 70N starts slightly north of east.
    bearing = initial_bearing_deg(GeoPoint(70, 0), GeoPoint(70, 1))
    assert 89.0 < bearing < 90.0


def test_initial_bearing_is_always_in_range() -> None:
    bearing = initial_bearing_deg(GeoPoint(0, 0), GeoPoint(1, -1e-12))
    assert 0.0 <= bearing < 360.0


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        (359.0, 1.0, 2.0),
        (1.0, 359.0, 2.0),
        (0.0, 360.0, 0.0),
        (10.0, 190.0, 180.0),
        (20.0, 65.0, 45.0),
        (-10.0, 10.0, 20.0),
        (720.0, 0.0, 0.0),
    ],
)
def test_angular_difference_wraps(a: float, b: float, expected: float) -> None:
    assert angular_difference_deg(a, b) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("value", "expected"),
    [(0.0, 0.0), (360.0, 0.0), (-10.0, 350.0), (725.0, 5.0), (-1e-15, 0.0)],
)
def test_normalize_bearing(value: float, expected: float) -> None:
    result = normalize_bearing(value)
    assert result == pytest.approx(expected)
    assert 0.0 <= result < 360.0


@pytest.mark.parametrize("bearing", [0.0, 45.0, 135.0, 270.0, 359.0])
def test_destination_point_round_trips(bearing: float) -> None:
    end = destination_point(BOSTON, bearing, 25.0)
    assert haversine_km(BOSTON, end) == pytest.approx(25.0, abs=1e-6)
    assert initial_bearing_deg(BOSTON, end) == pytest.approx(bearing, abs=1e-6)


def test_destination_point_wraps_longitude() -> None:
    end = destination_point(GeoPoint(0, 179.9), 90.0, 22.24)
    assert end.lon == pytest.approx(-179.9, abs=0.001)
