"""Community ADS-B feeds that serve readsb's JSON format: adsb.lol and adsb.fi.

Both return ``{"now": <ms>, "ac": [...]}`` with altitudes in feet, speeds in knots and
``alt_baro`` set to the string "ground" for aircraft on the surface.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any

import httpx

from overhead.core.models import Aircraft, GeoPoint
from overhead.providers.base import BadResponseError, PositionSnapshot, UnavailableError
from overhead.providers.http import send

log = logging.getLogger(__name__)

FEET_TO_M = 0.3048
KNOTS_TO_MPS = 0.514444
KM_PER_NM = 1.852
MAX_RADIUS_NM = 250

UrlBuilder = Callable[[GeoPoint, int], str]


def adsb_lol_url(center: GeoPoint, radius_nm: int) -> str:
    return f"https://api.adsb.lol/v2/point/{center.lat:.4f}/{center.lon:.4f}/{radius_nm}"


def adsb_fi_url(center: GeoPoint, radius_nm: int) -> str:
    return (
        "https://opendata.adsb.fi/api/v3/"
        f"lat/{center.lat:.4f}/lon/{center.lon:.4f}/dist/{radius_nm}"
    )


class ReadsbSource:
    """A position source for any readsb-format API."""

    def __init__(
        self,
        name: str,
        client: httpx.AsyncClient,
        url_builder: UrlBuilder,
        *,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        self._name = name
        self._client = client
        self._url_builder = url_builder
        self._headers = dict(headers or {})

    @property
    def name(self) -> str:
        return self._name

    async def nearby(self, center: GeoPoint, radius_km: float) -> PositionSnapshot:
        radius_nm = min(MAX_RADIUS_NM, max(1, math.ceil(radius_km / KM_PER_NM)))
        url = self._url_builder(center, radius_nm)
        response = await send(self._client, "GET", url, source=self.name, headers=self._headers)
        if response.status_code != httpx.codes.OK:
            raise UnavailableError(self.name, f"HTTP {response.status_code}")
        try:
            payload = response.json()
        except ValueError as exc:
            raise BadResponseError(self.name, "response was not JSON") from exc
        return parse_snapshot(payload, source=self.name)


def parse_snapshot(payload: object, *, source: str) -> PositionSnapshot:
    if not isinstance(payload, dict):
        raise BadResponseError(source, "expected a JSON object")
    rows, now_ms = payload.get("ac"), payload.get("now")
    if not isinstance(rows, list) or not isinstance(now_ms, int | float):
        raise BadResponseError(source, "missing 'ac' list or 'now' timestamp")

    aircraft: list[Aircraft] = []
    skipped = 0
    for row in rows:
        parsed = parse_aircraft(row)
        if parsed is None:
            skipped += 1
        else:
            aircraft.append(parsed)
    if skipped:
        log.debug("%s: skipped %d rows without a usable position", source, skipped)
    return PositionSnapshot(
        aircraft=tuple(aircraft),
        data_time=datetime.fromtimestamp(now_ms / 1000, tz=UTC),
        source=source,
        skipped=skipped,
    )


def parse_aircraft(row: object) -> Aircraft | None:
    """One readsb aircraft record, or None if it has no position."""
    if not isinstance(row, dict):
        return None
    hex_code, lat, lon = row.get("hex"), _number(row.get("lat")), _number(row.get("lon"))
    if not isinstance(hex_code, str) or lat is None or lon is None:
        return None

    alt_baro = row.get("alt_baro")
    on_ground = alt_baro == "ground"
    altitude_ft = _number(row.get("alt_geom"))
    if altitude_ft is None and not on_ground:
        altitude_ft = _number(alt_baro)
    track = _number(row.get("track"))
    if track is None:
        track = _number(row.get("true_heading"))
    speed_kt = _number(row.get("gs"))
    age = _number(row.get("seen_pos"))
    if age is None:
        age = _number(row.get("seen"))

    return Aircraft(
        hex=hex_code.strip().lower(),
        callsign=_text(row.get("flight")),
        position=GeoPoint(lat, lon),
        altitude_m=None if altitude_ft is None else altitude_ft * FEET_TO_M,
        on_ground=on_ground,
        track_deg=track,
        ground_speed_mps=None if speed_kt is None else speed_kt * KNOTS_TO_MPS,
        registration=_text(row.get("r")),
        type_code=_text(row.get("t")),
        position_age_s=age or 0.0,
    )


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if math.isfinite(value) else None


def _text(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    return value.strip() or None
