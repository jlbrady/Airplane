import math

import pytest

from overhead.core.sky import compass_point, elevation_angle_deg


def test_directly_overhead_is_ninety_degrees() -> None:
    assert elevation_angle_deg(0.0, 3000.0) == pytest.approx(90.0)


def test_directly_below_is_minus_ninety() -> None:
    assert elevation_angle_deg(0.0, 100.0, observer_altitude_m=500.0) == pytest.approx(-90.0)


def test_same_point_same_altitude_is_defined() -> None:
    assert elevation_angle_deg(0.0, 0.0) == 0.0


def test_nearby_plane_matches_flat_earth() -> None:
    # 1 km away at 1 km up: 45 degrees, curvature negligible.
    assert elevation_angle_deg(1.0, 1000.0) == pytest.approx(45.0, abs=0.01)


def test_typical_approach() -> None:
    # 10 km out at 3,000 m: atan(0.3) = 16.7 degrees, less a little curvature.
    angle = elevation_angle_deg(10.0, 3000.0)
    assert angle == pytest.approx(math.degrees(math.atan(0.3)), abs=0.1)
    assert angle < math.degrees(math.atan(0.3))


def test_curvature_hides_low_distant_planes() -> None:
    # Flat earth would say 0.02 degrees up; the curve of the earth drops it 30 m.
    assert elevation_angle_deg(30.0, 10.0) < 0.0


def test_cruising_plane_reaches_horizon_around_357_km() -> None:
    # Geometric horizon for 10 km altitude: sqrt(2 * R * h) ~ 357 km.
    assert elevation_angle_deg(340.0, 10_000.0) > 0.0
    assert elevation_angle_deg(375.0, 10_000.0) < 0.0


def test_higher_observer_sees_plane_lower() -> None:
    assert elevation_angle_deg(5.0, 1000.0, observer_altitude_m=500.0) < elevation_angle_deg(
        5.0, 1000.0
    )


@pytest.mark.parametrize(
    ("bearing", "expected"),
    [
        (0.0, "N"),
        (22.4, "N"),
        (22.6, "NE"),
        (45.0, "NE"),
        (90.0, "E"),
        (180.0, "S"),
        (247.5, "W"),
        (315.0, "NW"),
        (337.4, "NW"),
        (337.6, "N"),
        (359.9, "N"),
        (360.0, "N"),
        (-45.0, "NW"),
        (765.0, "NE"),
    ],
)
def test_compass_point(bearing: float, expected: str) -> None:
    assert compass_point(bearing) == expected
