import pytest

from overhead.core.geo import destination_point
from overhead.core.models import Aircraft, GeoPoint, ViewParams
from overhead.core.visibility import find_sightings

OBSERVER = GeoPoint(42.365833, -71.061944)


def view(
    bearing: float = 20.0,
    fov: float = 90.0,
    radius_km: float = 35.0,
    at: GeoPoint = OBSERVER,
) -> ViewParams:
    return ViewParams(position=at, bearing_deg=bearing, fov_deg=fov, radius_km=radius_km)


def plane(
    bearing: float,
    distance_km: float,
    *,
    altitude_m: float | None = 3000.0,
    on_ground: bool = False,
    age_s: float = 1.0,
    hex_code: str = "abc123",
    origin: GeoPoint = OBSERVER,
) -> Aircraft:
    return Aircraft(
        hex=hex_code,
        callsign="TST1",
        position=destination_point(origin, bearing, distance_km),
        altitude_m=altitude_m,
        on_ground=on_ground,
        track_deg=90.0,
        position_age_s=age_s,
    )


def test_keeps_plane_in_view() -> None:
    sightings, diagnostics = find_sightings([plane(20.0, 10.0)], view())
    assert len(sightings) == 1
    s = sightings[0]
    assert s.distance_km == pytest.approx(10.0, abs=1e-6)
    assert s.bearing_deg == pytest.approx(20.0, abs=1e-6)
    assert s.elevation_deg == pytest.approx(16.7, abs=0.1)
    assert diagnostics.shown == 1


def test_counts_each_exclusion_once_in_order() -> None:
    planes = [
        plane(20.0, 5.0, on_ground=True, hex_code="g"),
        plane(20.0, 5.0, age_s=120.0, hex_code="s"),
        plane(20.0, 50.0, hex_code="f"),
        plane(200.0, 10.0, hex_code="o"),
        plane(20.0, 30.0, altitude_m=10.0, hex_code="h"),
        plane(30.0, 8.0, hex_code="ok"),
        # On the ground *and* far away: counted once, as on the ground.
        plane(200.0, 80.0, on_ground=True, hex_code="g2"),
    ]
    sightings, d = find_sightings(planes, view())
    assert [s.aircraft.hex for s in sightings] == ["ok"]
    assert (d.total, d.on_ground, d.stale, d.too_far, d.outside_view, d.below_horizon) == (
        7,
        2,
        1,
        1,
        1,
        1,
    )
    assert d.in_range == 3
    assert d.shown == 1


def test_sorted_nearest_first() -> None:
    planes = [plane(20.0, 20.0, hex_code="far"), plane(25.0, 3.0, hex_code="near")]
    sightings, _ = find_sightings(planes, view())
    assert [s.aircraft.hex for s in sightings] == ["near", "far"]


def test_radius_edge_is_inclusive() -> None:
    sightings, _ = find_sightings([plane(20.0, 34.999)], view())
    assert len(sightings) == 1


@pytest.mark.parametrize(
    ("view_bearing", "plane_bearing", "visible"),
    [
        (350.0, 5.0, True),  # view straddles north
        (350.0, 335.0, True),
        (350.0, 325.0, False),  # 25 degrees off a 40-degree cone
        (0.0, 359.0, True),
        (0.0, 19.0, True),
        (0.0, 21.0, False),
        (360.0, 1.0, True),  # 360 is the same as 0
        (10.0, 350.0, True),
    ],
)
def test_view_cone_wraps_around_north(
    view_bearing: float, plane_bearing: float, visible: bool
) -> None:
    sightings, d = find_sightings([plane(plane_bearing, 10.0)], view(view_bearing, fov=40.0))
    assert bool(sightings) is visible
    assert d.outside_view == (0 if visible else 1)


def test_full_circle_view_keeps_every_direction() -> None:
    planes = [plane(b, 10.0, hex_code=str(b)) for b in (0.0, 90.0, 180.0, 270.0)]
    sightings, _ = find_sightings(planes, view(fov=360.0))
    assert len(sightings) == 4


def test_plane_directly_overhead_is_in_every_view() -> None:
    overhead = Aircraft(
        hex="top",
        callsign=None,
        position=OBSERVER,
        altitude_m=2500.0,
        on_ground=False,
        track_deg=None,
    )
    sightings, _ = find_sightings([overhead], view(bearing=200.0, fov=20.0))
    assert len(sightings) == 1
    assert sightings[0].elevation_deg == pytest.approx(90.0)


def test_near_zenith_plane_behind_observer_is_kept() -> None:
    # 300 m behind the observer at 3,000 m: about 84 degrees up.
    sightings, _ = find_sightings([plane(200.0, 0.3)], view(bearing=20.0, fov=30.0))
    assert len(sightings) == 1


def test_low_plane_behind_observer_is_excluded() -> None:
    sightings, d = find_sightings([plane(200.0, 5.0, altitude_m=500.0)], view(bearing=20.0))
    assert sightings == []
    assert d.outside_view == 1


def test_unknown_altitude_is_kept_without_elevation() -> None:
    sightings, _ = find_sightings([plane(20.0, 10.0, altitude_m=None)], view())
    assert len(sightings) == 1
    assert sightings[0].elevation_deg is None


def test_high_latitude_observer() -> None:
    tromso = GeoPoint(69.65, 18.96)
    planes = [
        plane(90.0, 20.0, hex_code="east", origin=tromso),
        plane(270.0, 20.0, hex_code="west", origin=tromso),
    ]
    sightings, d = find_sightings(planes, view(bearing=90.0, fov=60.0, at=tromso))
    assert [s.aircraft.hex for s in sightings] == ["east"]
    assert d.outside_view == 1


def test_empty_input() -> None:
    sightings, d = find_sightings([], view())
    assert sightings == []
    assert d.total == 0
    assert d.shown == 0
