"""Which aircraft is the observer looking at? Filters with a count for every exclusion."""

from __future__ import annotations

from collections.abc import Iterable

from overhead.core.geo import angular_difference_deg, haversine_km, initial_bearing_deg
from overhead.core.models import Aircraft, Diagnostics, Sighting, ViewParams
from overhead.core.sky import elevation_angle_deg

STALE_AFTER_S = 60.0
"""Positions older than this are dropped: at airliner speed the plane has moved ~15 km."""

NEAR_ZENITH_DEG = 80.0
"""Aircraft this high in the sky are close to straight up, which is in every view."""


def find_sightings(
    aircraft: Iterable[Aircraft],
    view: ViewParams,
    *,
    stale_after_s: float = STALE_AFTER_S,
) -> tuple[list[Sighting], Diagnostics]:
    """Keep aircraft that are airborne, recent, within the radius, in the view and above
    the horizon. Returns them nearest first, with counts of everything filtered out.

    Checks run in that order, and each aircraft is counted against the first check it
    fails, so the diagnostics add up to the total.
    """
    total = on_ground = stale = too_far = outside_view = below_horizon = 0
    half_fov = view.fov_deg / 2.0
    sightings: list[Sighting] = []

    for plane in aircraft:
        total += 1
        if plane.on_ground:
            on_ground += 1
            continue
        if plane.position_age_s > stale_after_s:
            stale += 1
            continue

        distance = haversine_km(view.position, plane.position)
        if distance > view.radius_km:
            too_far += 1
            continue

        elevation = (
            None if plane.altitude_m is None else elevation_angle_deg(distance, plane.altitude_m)
        )
        bearing = initial_bearing_deg(view.position, plane.position)
        near_zenith = elevation is not None and elevation >= NEAR_ZENITH_DEG
        if not near_zenith and angular_difference_deg(view.bearing_deg, bearing) > half_fov:
            outside_view += 1
            continue

        if elevation is not None and elevation < 0.0:
            below_horizon += 1
            continue

        sightings.append(
            Sighting(
                aircraft=plane,
                distance_km=distance,
                bearing_deg=bearing,
                elevation_deg=elevation,
            )
        )

    sightings.sort(key=lambda s: (s.distance_km, s.aircraft.hex))
    return sightings, Diagnostics(
        total=total,
        on_ground=on_ground,
        stale=stale,
        too_far=too_far,
        outside_view=outside_view,
        below_horizon=below_horizon,
    )
