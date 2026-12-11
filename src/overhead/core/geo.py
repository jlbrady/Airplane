"""Spherical-earth geometry. Accurate to well under 0.5% at the distances this app uses."""

from __future__ import annotations

import math

from overhead.core.models import GeoPoint

EARTH_RADIUS_KM = 6371.0088
"""Mean earth radius (IUGG)."""


def normalize_bearing(degrees: float) -> float:
    """Map any angle onto [0, 360)."""
    result = degrees % 360.0
    # -1e-15 % 360 is 360.0 in floating point; fold it back to 0.
    return 0.0 if result >= 360.0 else result


def haversine_km(a: GeoPoint, b: GeoPoint) -> float:
    """Great-circle distance between two points."""
    lat1, lat2 = math.radians(a.lat), math.radians(b.lat)
    dlat = lat2 - lat1
    dlon = math.radians(b.lon - a.lon)
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(h)))


def initial_bearing_deg(origin: GeoPoint, target: GeoPoint) -> float:
    """Direction to set off in from ``origin`` to reach ``target``, degrees from true north."""
    lat1, lat2 = math.radians(origin.lat), math.radians(target.lat)
    dlon = math.radians(target.lon - origin.lon)
    y = math.sin(dlon) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon)
    return normalize_bearing(math.degrees(math.atan2(y, x)))


def angular_difference_deg(a: float, b: float) -> float:
    """Smallest angle between two bearings, in [0, 180]. Handles the 359°/1° wraparound."""
    diff = abs(a - b) % 360.0
    return min(diff, 360.0 - diff)


def destination_point(origin: GeoPoint, bearing_deg: float, distance_km: float) -> GeoPoint:
    """The point reached by travelling ``distance_km`` from ``origin`` on ``bearing_deg``."""
    delta = distance_km / EARTH_RADIUS_KM
    theta = math.radians(bearing_deg)
    lat1, lon1 = math.radians(origin.lat), math.radians(origin.lon)
    lat2 = math.asin(
        math.sin(lat1) * math.cos(delta) + math.cos(lat1) * math.sin(delta) * math.cos(theta)
    )
    lon2 = lon1 + math.atan2(
        math.sin(theta) * math.sin(delta) * math.cos(lat1),
        math.cos(delta) - math.sin(lat1) * math.sin(lat2),
    )
    lon = (math.degrees(lon2) + 540.0) % 360.0 - 180.0
    return GeoPoint(lat=math.degrees(lat2), lon=lon)
