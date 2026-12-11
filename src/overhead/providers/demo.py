"""Demo data: one recorded snapshot over Boston, used when live sources are down.

It is always labelled as demo data. Positions are as recorded; they are not moved to
wherever the visitor is, so the demo only makes sense around its own location.
"""

from __future__ import annotations

import json
from datetime import datetime
from functools import cache
from importlib import resources
from typing import Any

from overhead.core.models import Airport, GeoPoint, Route, SourceKind
from overhead.data import load_airports
from overhead.providers.base import PositionSnapshot
from overhead.providers.readsb import parse_snapshot

NAME = "Demo data"


@cache
def _load(name: str) -> Any:
    text = resources.files("overhead.data").joinpath("demo", name).read_text(encoding="utf-8")
    return json.loads(text)


class DemoPositionSource:
    @property
    def name(self) -> str:
        return NAME

    @property
    def center(self) -> GeoPoint:
        """Where the snapshot was recorded."""
        raw = _load("positions.json")["center"]
        return GeoPoint(float(raw["lat"]), float(raw["lon"]))

    @property
    def recorded_at(self) -> datetime:
        return datetime.fromisoformat(_load("positions.json")["recorded_at"])

    async def nearby(self, center: GeoPoint, radius_km: float) -> PositionSnapshot:
        snapshot = parse_snapshot(_load("positions.json"), source=NAME)
        return PositionSnapshot(
            aircraft=snapshot.aircraft,
            data_time=snapshot.data_time,
            source=NAME,
            kind=SourceKind.DEMO,
            skipped=snapshot.skipped,
        )


class DemoRouteSource:
    def __init__(self, airports: dict[str, Airport] | None = None) -> None:
        self._airports = airports if airports is not None else load_airports()

    @property
    def name(self) -> str:
        return NAME

    async def route_for(self, callsign: str) -> Route | None:
        entry = _load("routes.json")["routes"].get(callsign.strip().upper())
        if entry is None:
            return None
        origin = self._airports.get(entry["origin"]) or Airport(entry["origin"], None, "")
        destination = self._airports.get(entry["destination"]) or Airport(
            entry["destination"], None, ""
        )
        return Route(origin=origin, destination=destination, source=NAME)
