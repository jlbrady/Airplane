"""Where an aircraft appears in the sky to someone standing on the ground."""

from __future__ import annotations

import math

from overhead.core.geo import EARTH_RADIUS_KM, normalize_bearing

_EARTH_RADIUS_M = EARTH_RADIUS_KM * 1000.0
_COMPASS_POINTS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")


def elevation_angle_deg(
    ground_distance_km: float,
    altitude_m: float,
    observer_altitude_m: float = 0.0,
) -> float:
    """Angle of the aircraft above the observer's horizon, in degrees.

    Places observer and aircraft on a spherical earth, so the earth's curvature is
    included: a plane at 10,000 m and 350 km away sits on the horizon. Atmospheric
    refraction (which lifts low objects by up to about half a degree) is ignored.

    Returns 90 for an aircraft directly overhead, and a negative angle for one below
    the horizon.
    """
    theta = ground_distance_km / EARTH_RADIUS_KM
    observer_r = _EARTH_RADIUS_M + observer_altitude_m
    aircraft_r = _EARTH_RADIUS_M + altitude_m
    up = aircraft_r * math.cos(theta) - observer_r
    across = aircraft_r * math.sin(theta)
    if up == 0.0 and across == 0.0:
        return 0.0
    return math.degrees(math.atan2(up, across))


def compass_point(bearing_deg: float) -> str:
    """Eight-point compass name for a bearing: N, NE, E, SE, S, SW, W or NW."""
    index = round(normalize_bearing(bearing_deg) / 45.0) % 8
    return _COMPASS_POINTS[index]
