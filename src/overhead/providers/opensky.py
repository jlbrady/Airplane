"""OpenSky Network live positions (/states/all), with optional OAuth2 client credentials.

Optional: OpenSky blocks AWS and other large cloud providers, so this source suits the
CLI and self-hosted deployments, not Vercel. Route lookup is deliberately not offered:
OpenSky's flights endpoints only list finished flights, so they cannot say where a plane
in the air is going.
"""

from __future__ import annotations

import math
import time
from datetime import UTC, datetime
from typing import Any

import httpx

from overhead.core.geo import EARTH_RADIUS_KM
from overhead.core.models import Aircraft, GeoPoint
from overhead.providers.base import BadResponseError, PositionSnapshot, UnavailableError
from overhead.providers.http import send

STATES_URL = "https://opensky-network.org/api/states/all"
TOKEN_URL = (
    "https://auth.opensky-network.org/auth/realms/opensky-network/protocol/openid-connect/token"  # noqa: S105
)
TOKEN_REFRESH_MARGIN_S = 30.0
NAME = "OpenSky"

# State vector indexes, from the REST API docs.
ICAO24, CALLSIGN, TIME_POSITION, LAST_CONTACT, LON, LAT = 0, 1, 3, 4, 5, 6
BARO_ALTITUDE, ON_GROUND, VELOCITY, TRUE_TRACK, GEO_ALTITUDE = 7, 8, 9, 10, 13
MIN_ROW_LENGTH = 17

BBox = tuple[float, float, float, float]


class OpenSkySource:
    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        client_id: str | None = None,
        client_secret: str | None = None,
        clock: Any = time.monotonic,
    ) -> None:
        self._client = client
        self._client_id = client_id
        self._client_secret = client_secret
        self._clock = clock
        self._token: str | None = None
        self._token_expires = 0.0

    @property
    def name(self) -> str:
        return NAME

    async def nearby(self, center: GeoPoint, radius_km: float) -> PositionSnapshot:
        aircraft: list[Aircraft] = []
        skipped = 0
        data_time = datetime.now(UTC)
        for box in bounding_boxes(center, radius_km):
            payload = await self._get_states(box)
            parsed, box_skipped, data_time = parse_states(payload)
            aircraft.extend(parsed)
            skipped += box_skipped
        return PositionSnapshot(
            aircraft=tuple(aircraft), data_time=data_time, source=NAME, skipped=skipped
        )

    async def _get_states(self, box: BBox) -> object:
        params = dict(zip(("lamin", "lomin", "lamax", "lomax"), box, strict=True))
        for attempt in range(2):
            headers = await self._auth_headers(force_refresh=attempt > 0)
            response = await send(
                self._client, "GET", STATES_URL, source=NAME, params=params, headers=headers
            )
            if response.status_code == httpx.codes.UNAUTHORIZED and headers and attempt == 0:
                continue  # token rejected early: fetch a new one once
            if response.status_code != httpx.codes.OK:
                raise UnavailableError(NAME, f"HTTP {response.status_code}")
            try:
                return response.json()
            except ValueError as exc:
                raise BadResponseError(NAME, "response was not JSON") from exc
        raise UnavailableError(NAME, "authentication failed")

    async def _auth_headers(self, *, force_refresh: bool) -> dict[str, str]:
        if not (self._client_id and self._client_secret):
            return {}
        if force_refresh or self._token is None or self._clock() >= self._token_expires:
            await self._refresh_token()
        return {"Authorization": f"Bearer {self._token}"}

    async def _refresh_token(self) -> None:
        response = await send(
            self._client,
            "POST",
            TOKEN_URL,
            source=NAME,
            data={
                "grant_type": "client_credentials",
                "client_id": self._client_id or "",
                "client_secret": self._client_secret or "",
            },
        )
        if response.status_code != httpx.codes.OK:
            raise UnavailableError(NAME, f"token request failed (HTTP {response.status_code})")
        try:
            body = response.json()
        except ValueError as exc:
            raise BadResponseError(NAME, "token response was not JSON") from exc
        token = body.get("access_token") if isinstance(body, dict) else None
        if not isinstance(token, str) or not token:
            raise BadResponseError(NAME, "token response had no access_token")
        expires_in = body.get("expires_in")
        lifetime = float(expires_in) if isinstance(expires_in, int | float) else 1800.0
        self._token = token
        self._token_expires = self._clock() + max(lifetime - TOKEN_REFRESH_MARGIN_S, 30.0)


def bounding_boxes(center: GeoPoint, radius_km: float) -> list[BBox]:
    """Boxes covering the circle, split in two where it crosses the antimeridian."""
    angular_radius = radius_km / EARTH_RADIUS_KM
    north = center.lat + math.degrees(angular_radius)
    south = center.lat - math.degrees(angular_radius)
    if north >= 90.0 or south <= -90.0:
        return [(max(-90.0, south), -180.0, min(90.0, north), 180.0)]
    # Widest longitude extent of a small circle on a sphere.
    half_span = math.degrees(
        math.asin(min(1.0, math.sin(angular_radius) / math.cos(math.radians(center.lat))))
    )
    west, east = center.lon - half_span, center.lon + half_span
    if west < -180.0:
        return [(south, west + 360.0, north, 180.0), (south, -180.0, north, east)]
    if east > 180.0:
        return [(south, west, north, 180.0), (south, -180.0, north, east - 360.0)]
    return [(south, west, north, east)]


def parse_states(payload: object) -> tuple[list[Aircraft], int, datetime]:
    if not isinstance(payload, dict) or not isinstance(payload.get("time"), int):
        raise BadResponseError(NAME, "expected an object with a 'time' field")
    snapshot_time: int = payload["time"]
    rows = payload.get("states") or []
    if not isinstance(rows, list):
        raise BadResponseError(NAME, "'states' was not a list")
    aircraft: list[Aircraft] = []
    skipped = 0
    for row in rows:
        parsed = parse_state(row, snapshot_time)
        if parsed is None:
            skipped += 1
        else:
            aircraft.append(parsed)
    return aircraft, skipped, datetime.fromtimestamp(snapshot_time, tz=UTC)


def parse_state(row: object, snapshot_time: int) -> Aircraft | None:
    if not isinstance(row, list) or len(row) < MIN_ROW_LENGTH:
        return None
    lat, lon = _number(row[LAT]), _number(row[LON])
    if not isinstance(row[ICAO24], str) or lat is None or lon is None:
        return None
    altitude = _number(row[GEO_ALTITUDE])
    if altitude is None:
        altitude = _number(row[BARO_ALTITUDE])
    time_position = _number(row[TIME_POSITION])
    callsign = row[CALLSIGN].strip() if isinstance(row[CALLSIGN], str) else ""
    return Aircraft(
        hex=row[ICAO24].strip().lower(),
        callsign=callsign or None,
        position=GeoPoint(lat, lon),
        altitude_m=altitude,
        on_ground=row[ON_GROUND] is True,
        track_deg=_number(row[TRUE_TRACK]),
        ground_speed_mps=_number(row[VELOCITY]),
        position_age_s=0.0 if time_position is None else max(0.0, snapshot_time - time_position),
    )


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)
