"""Bundled reference data: airports and airlines. See LICENSES.md in this folder."""

from __future__ import annotations

import csv
from functools import cache
from importlib import resources

from overhead.core.models import Airline, Airport, GeoPoint


def _rows(name: str) -> list[dict[str, str]]:
    text = resources.files(__package__).joinpath(name).read_text(encoding="utf-8")
    return list(csv.DictReader(text.splitlines()))


@cache
def load_airports() -> dict[str, Airport]:
    """Airports keyed by ICAO code and by IATA code (upper case)."""
    directory: dict[str, Airport] = {}
    for row in _rows("airports.csv"):
        airport = Airport(
            icao=row["icao"] or None,
            iata=row["iata"] or None,
            name=row["name"],
            city=row["city"] or None,
            country=row["country"] or None,
            position=GeoPoint(float(row["lat"]), float(row["lon"])),
        )
        if airport.icao:
            directory.setdefault(airport.icao, airport)
        if airport.iata:
            directory.setdefault(airport.iata, airport)
    return directory


@cache
def load_airlines() -> dict[str, Airline]:
    """Airlines keyed by ICAO designator, the first three letters of an airline callsign."""
    return {
        row["icao"]: Airline(icao=row["icao"], name=row["name"], iata=row["iata"] or None)
        for row in _rows("airlines.csv")
    }
