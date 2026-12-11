"""Route rules: how candidate routes are merged, named and sanity-checked.

The merge rule
--------------
Route sources are asked in priority order. A route is taken **whole from one source**:
the first source that returns both an origin and a destination wins. Origins and
destinations are never mixed across sources, because pairing one source's origin with
another's destination can invent a route nobody flies.

After a route is chosen, missing airport details (city, name, position) are filled from
the bundled airport directory. That never changes which airports the route names.

Finally the route is checked against the aircraft's position. Callsign databases go
stale, so a route whose airports the plane is nowhere near is marked implausible
rather than shown as fact.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Mapping
from dataclasses import replace

from overhead.core.geo import EARTH_RADIUS_KM, haversine_km, initial_bearing_deg
from overhead.core.models import Airline, Airport, GeoPoint, Route

_AIRLINE_CALLSIGN = re.compile(r"^([A-Z]{3})(\d[0-9A-Z]{0,4})$")

PLAUSIBLE_MIN_SLACK_KM = 60.0
PLAUSIBLE_DETOUR_RATIO = 0.12
PLAUSIBLE_END_SLACK_KM = 50.0


def choose_route(candidates: Iterable[Route | None]) -> Route | None:
    """The first complete candidate, in the order given (highest priority first)."""
    for route in candidates:
        if route is not None and _has_airport(route.origin) and _has_airport(route.destination):
            return route
    return None


def _has_airport(airport: Airport) -> bool:
    return bool(airport.icao or airport.iata)


def airline_designator(callsign: str | None) -> str | None:
    """The ICAO airline code in an airline-style callsign ("DAL2646" -> "DAL").

    Private and general-aviation callsigns (often the registration, like "N824AH")
    have no airline designator, and return None.
    """
    if not callsign:
        return None
    match = _AIRLINE_CALLSIGN.match(callsign.strip().upper())
    return match.group(1) if match else None


def find_airline(callsign: str | None, airlines: Mapping[str, Airline]) -> Airline | None:
    designator = airline_designator(callsign)
    return airlines.get(designator) if designator else None


def fill_airport(airport: Airport, directory: Mapping[str, Airport]) -> Airport:
    """Fill a route airport's missing details from the directory, keyed by ICAO or IATA.

    Values the route source already gave are kept.
    """
    known = None
    for code in (airport.icao, airport.iata):
        if code and (known := directory.get(code.upper())):
            break
    if known is None:
        return airport
    return Airport(
        icao=airport.icao or known.icao,
        iata=airport.iata or known.iata,
        name=airport.name or known.name,
        city=airport.city or known.city,
        country=airport.country or known.country,
        position=airport.position or known.position,
    )


def fill_route(route: Route, directory: Mapping[str, Airport]) -> Route:
    return replace(
        route,
        origin=fill_airport(route.origin, directory),
        destination=fill_airport(route.destination, directory),
    )


def is_plausible(route: Route, position: GeoPoint) -> bool | None:
    """Whether an aircraft at ``position`` could be flying ``route``.

    Measures the aircraft against the great-circle path from origin to destination:

    - sideways (cross-track) it may be off by the larger of 60 km and 12% of the route,
      since real flights follow airways and weather;
    - along the path it may be up to 50 km before the origin or past the destination,
      for departure turns and approach patterns.

    Returns None when either airport's position is unknown.
    """
    origin, destination = route.origin.position, route.destination.position
    if origin is None or destination is None:
        return None
    length = haversine_km(origin, destination)
    cross, along = _track_offsets_km(origin, destination, position)
    sideways_allowance = max(PLAUSIBLE_MIN_SLACK_KM, PLAUSIBLE_DETOUR_RATIO * length)
    return (
        abs(cross) <= sideways_allowance
        and -PLAUSIBLE_END_SLACK_KM <= along <= length + PLAUSIBLE_END_SLACK_KM
    )


def _track_offsets_km(start: GeoPoint, end: GeoPoint, point: GeoPoint) -> tuple[float, float]:
    """Cross-track and along-track distance of ``point`` relative to the path start -> end.

    Along-track is negative when the point is behind ``start``.
    """
    to_point = haversine_km(start, point) / EARTH_RADIUS_KM
    angle = math.radians(initial_bearing_deg(start, point) - initial_bearing_deg(start, end))
    cross = math.asin(max(-1.0, min(1.0, math.sin(to_point) * math.sin(angle))))
    cos_cross = math.cos(cross)
    along = math.acos(max(-1.0, min(1.0, math.cos(to_point) / cos_cross))) if cos_cross else 0.0
    if math.cos(angle) < 0:
        along = -along
    return cross * EARTH_RADIUS_KM, along * EARTH_RADIUS_KM


def check_plausibility(route: Route, position: GeoPoint) -> Route:
    return replace(route, plausible=is_plausible(route, position))
