"""Shared fetch areas: every view inside one grid cell asks upstream for the same area.

A visitor's exact position and radius only matter for filtering, which is cheap and
local. Fetching a fixed-size area around a snapped cell centre means nearby visitors
(and the same visitor turning the dial) produce identical upstream requests, which the
CDN or the in-memory cache can then share.
"""

from __future__ import annotations

from overhead.core.models import GeoPoint

CELL_DEG = 0.1
MAX_RADIUS_KM = 100.0
AREA_RADIUS_KM = 110.0
"""Covers any view inside a cell: 100 km radius plus the ~8 km cell half-diagonal."""


def cell_center(point: GeoPoint) -> GeoPoint:
    """The centre of the 0.1-degree grid cell containing ``point``."""
    lat = round(round(point.lat / CELL_DEG) * CELL_DEG, 1)
    lon = round(round(point.lon / CELL_DEG) * CELL_DEG, 1)
    lon = (lon + 180.0) % 360.0 - 180.0
    return GeoPoint(max(-90.0, min(90.0, lat)), round(lon, 1))


def is_cell_center(point: GeoPoint) -> bool:
    return cell_center(point) == point
