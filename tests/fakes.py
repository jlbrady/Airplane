"""Hand-written fakes for the provider Protocols, shared by service and API tests."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

from overhead.core.geo import destination_point
from overhead.core.models import Aircraft, Airline, Airport, GeoPoint, Route, SourceKind
from overhead.providers.base import PositionSnapshot, UpstreamError

BOSTON = GeoPoint(42.365833, -71.061944)
DATA_TIME = datetime(2026, 12, 11, 15, 0, 0, tzinfo=UTC)

BOS = Airport("KBOS", "BOS", "Logan", "Boston", "US", GeoPoint(42.3656, -71.0096))
JFK = Airport("KJFK", "JFK", "John F. Kennedy", "New York", "US", GeoPoint(40.6398, -73.7789))
YYZ = Airport("CYYZ", "YYZ", "Pearson", "Toronto", "CA", GeoPoint(43.6772, -79.6306))
AIRPORTS = {code: a for a in (BOS, JFK, YYZ) for code in (a.icao, a.iata) if code}
AIRLINES = {
    "JBU": Airline("JBU", "JetBlue Airways", "B6"),
    "ACA": Airline("ACA", "Air Canada", "AC"),
}


def plane(
    callsign: str | None,
    bearing: float = 20.0,
    distance_km: float = 10.0,
    *,
    hex_code: str | None = None,
    altitude_m: float = 3000.0,
    on_ground: bool = False,
    origin: GeoPoint = BOSTON,
) -> Aircraft:
    return Aircraft(
        hex=hex_code or (callsign or "abcdef").lower()[:6],
        callsign=callsign,
        position=destination_point(origin, bearing, distance_km),
        altitude_m=altitude_m,
        on_ground=on_ground,
        track_deg=200.0,
    )


class FakePositions:
    def __init__(
        self,
        name: str,
        aircraft: list[Aircraft] | None = None,
        *,
        error: UpstreamError | None = None,
        kind: SourceKind = SourceKind.LIVE,
        center: GeoPoint = BOSTON,
    ) -> None:
        self._name = name
        self.aircraft = aircraft or []
        self.error = error
        self.kind = kind
        self.center = center
        self.calls: list[tuple[GeoPoint, float]] = []

    @property
    def name(self) -> str:
        return self._name

    async def nearby(self, center: GeoPoint, radius_km: float) -> PositionSnapshot:
        self.calls.append((center, radius_km))
        if self.error is not None:
            raise self.error
        return PositionSnapshot(
            aircraft=tuple(self.aircraft), data_time=DATA_TIME, source=self.name, kind=self.kind
        )


class FakeRoutes:
    def __init__(
        self,
        name: str,
        routes: dict[str, tuple[str, str]] | None = None,
        *,
        error: UpstreamError | None = None,
        delay_s: float = 0.0,
    ) -> None:
        self._name = name
        self.routes = routes or {}
        self.error = error
        self.delay_s = delay_s
        self.asked: list[str] = []
        self.active = 0
        self.max_active = 0

    @property
    def name(self) -> str:
        return self._name

    async def route_for(self, callsign: str) -> Route | None:
        self.asked.append(callsign)
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        try:
            await asyncio.sleep(self.delay_s)
            if self.error is not None:
                raise self.error
            codes = self.routes.get(callsign)
            if codes is None:
                return None
            # Codes only: the service must fill names and positions from the directory.
            origin, destination = (Airport(c, None, "") for c in codes)
            return Route(origin=origin, destination=destination, source=self.name)
        finally:
            self.active -= 1
