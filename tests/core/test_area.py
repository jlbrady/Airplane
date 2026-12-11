import pytest

from overhead.core.area import AREA_RADIUS_KM, MAX_RADIUS_KM, cell_center, is_cell_center
from overhead.core.geo import haversine_km
from overhead.core.models import GeoPoint


@pytest.mark.parametrize(
    ("point", "expected"),
    [
        (GeoPoint(42.365833, -71.061944), GeoPoint(42.4, -71.1)),
        (GeoPoint(42.34, -71.04), GeoPoint(42.3, -71.0)),
        (GeoPoint(0.0, 0.0), GeoPoint(0.0, 0.0)),
        (GeoPoint(-33.86, 151.21), GeoPoint(-33.9, 151.2)),
        (GeoPoint(89.99, 10.0), GeoPoint(90.0, 10.0)),
        (GeoPoint(10.0, 179.97), GeoPoint(10.0, -180.0)),  # antimeridian wraps
        (GeoPoint(10.0, -179.97), GeoPoint(10.0, -180.0)),
    ],
)
def test_cell_center(point: GeoPoint, expected: GeoPoint) -> None:
    assert cell_center(point) == expected


def test_nearby_points_share_a_cell() -> None:
    assert cell_center(GeoPoint(42.36, -71.06)) == cell_center(GeoPoint(42.37, -71.07))


def test_centres_are_exact_and_stable() -> None:
    centre = cell_center(GeoPoint(42.36, -71.06))
    assert is_cell_center(centre)
    assert str(centre.lat) == "42.4"  # no float noise in URLs and cache keys
    assert not is_cell_center(GeoPoint(42.37, -71.1))


@pytest.mark.parametrize("lat", [0.0, 42.0, 70.0])
def test_area_covers_any_view_in_the_cell(lat: float) -> None:
    corner = GeoPoint(lat + 0.0499, 0.0499)
    assert haversine_km(cell_center(corner), corner) + MAX_RADIUS_KM <= AREA_RADIUS_KM
