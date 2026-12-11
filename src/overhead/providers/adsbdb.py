"""adsbdb: callsign to scheduled route, live.

Its route data may not be copied or republished, so responses are only held in
memory (see cache.py) and never written to disk or bundled.
"""

from __future__ import annotations

import re
from typing import Any

import httpx

from overhead.core.models import Airline, Airport, GeoPoint, Route
from overhead.providers.base import BadResponseError, UnavailableError
from overhead.providers.http import send

NAME = "adsbdb"
CALLSIGN_URL = "https://api.adsbdb.com/v0/callsign/{callsign}"
_VALID_CALLSIGN = re.compile(r"^[A-Z0-9]{2,8}$")


class AdsbdbRouteSource:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    @property
    def name(self) -> str:
        return NAME

    async def route_for(self, callsign: str) -> Route | None:
        callsign = callsign.strip().upper()
        if not _VALID_CALLSIGN.match(callsign):
            return None
        url = CALLSIGN_URL.format(callsign=callsign)
        response = await send(self._client, "GET", url, source=NAME)
        if response.status_code == httpx.codes.NOT_FOUND:
            return None  # adsbdb answers 404 {"response": "unknown callsign"}
        if response.status_code != httpx.codes.OK:
            raise UnavailableError(NAME, f"HTTP {response.status_code}")
        try:
            payload = response.json()
        except ValueError as exc:
            raise BadResponseError(NAME, "response was not JSON") from exc
        return parse_route(payload)


def parse_route(payload: Any) -> Route | None:
    response = payload.get("response") if isinstance(payload, dict) else None
    flightroute = response.get("flightroute") if isinstance(response, dict) else None
    if not isinstance(flightroute, dict):
        raise BadResponseError(NAME, "no 'response.flightroute' object")
    origin = _airport(flightroute.get("origin"))
    destination = _airport(flightroute.get("destination"))
    if origin is None or destination is None:
        return None
    return Route(
        origin=origin,
        destination=destination,
        source=NAME,
        airline=_airline(flightroute.get("airline")),
    )


def _airport(raw: Any) -> Airport | None:
    if not isinstance(raw, dict):
        return None
    icao, iata = _code(raw.get("icao_code")), _code(raw.get("iata_code"))
    if not icao and not iata:
        return None
    lat, lon = raw.get("latitude"), raw.get("longitude")
    position = (
        GeoPoint(float(lat), float(lon))
        if isinstance(lat, int | float) and isinstance(lon, int | float)
        else None
    )
    return Airport(
        icao=icao,
        iata=iata,
        name=_text(raw.get("name")) or "",
        city=_text(raw.get("municipality")),
        country=_text(raw.get("country_iso_name")),
        position=position,
    )


def _airline(raw: Any) -> Airline | None:
    if not isinstance(raw, dict):
        return None
    icao, name = _code(raw.get("icao")), _text(raw.get("name"))
    if not icao or not name:
        return None
    return Airline(icao=icao, name=name, iata=_code(raw.get("iata")))


def _code(value: Any) -> str | None:
    text = _text(value)
    return text.upper() if text else None


def _text(value: Any) -> str | None:
    return value.strip() or None if isinstance(value, str) else None
