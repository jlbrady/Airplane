"""Text formatting for the CLI. The web UI has its own copy of these rules in TypeScript."""

from __future__ import annotations

from enum import StrEnum

from overhead.core.models import Airport, Route, Sighting
from overhead.core.routes import airline_designator
from overhead.core.sky import compass_point

M_TO_FT = 3.280839895
KM_TO_MI = 0.621371192


class Units(StrEnum):
    IMPERIAL = "imperial"
    METRIC = "metric"


def altitude(metres: float | None, units: Units) -> str:
    if metres is None:
        return "altitude unknown"
    if units is Units.IMPERIAL:
        return f"{round(metres * M_TO_FT, -2):,.0f} ft"
    return f"{round(metres, -1):,.0f} m"


def distance(km: float, units: Units) -> str:
    value, unit = (km * KM_TO_MI, "mi") if units is Units.IMPERIAL else (km, "km")
    return f"{value:.1f} {unit}" if value < 10 else f"{value:,.0f} {unit}"


def where_in_sky(bearing_deg: float, elevation_deg: float | None) -> str:
    """'NE, 12° above horizon', the phrase someone outside can act on."""
    direction = compass_point(bearing_deg)
    if elevation_deg is None:
        return direction
    if elevation_deg >= 85:
        return "almost straight up"
    return f"{direction}, {round(elevation_deg)}° above horizon"


def place(airport: Airport) -> str:
    return airport.city or airport.name or airport.code


def route_text(route: Route | None) -> str:
    if route is None:
        return "Route unknown"
    text = f"{place(route.origin)} → {place(route.destination)}"
    return f"{text} (unconfirmed)" if route.plausible is False else text


def flight_name(s: Sighting) -> str:
    callsign = s.aircraft.callsign or s.aircraft.registration or s.aircraft.hex.upper()
    if s.airline is not None:
        return f"{s.airline.name} · {callsign}"
    if airline_designator(callsign) is None and s.aircraft.type_code:
        return f"{callsign} · {s.aircraft.type_code}"
    return callsign
