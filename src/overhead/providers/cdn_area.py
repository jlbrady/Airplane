"""Reads a shared fetch area through this app's own CDN-cached /api/area endpoint.

On serverless hosts each function instance has its own memory, so nothing is shared
between visitors in-process. Asking for the area through the public URL instead lets the
CDN answer repeat requests: one upstream call per grid cell per cache period, however
many people are looking.
"""

from __future__ import annotations

import httpx
from pydantic import ValidationError

from overhead.api.schemas import AreaResponse
from overhead.core.area import is_cell_center
from overhead.core.models import GeoPoint
from overhead.providers.base import BadResponseError, PositionSnapshot, UnavailableError
from overhead.providers.http import send

NAME = "shared area"


class CdnAreaSource:
    def __init__(self, client: httpx.AsyncClient, base_url: str) -> None:
        self._client = client
        self._url = base_url.rstrip("/") + "/api/area"

    @property
    def name(self) -> str:
        return NAME

    async def nearby(self, center: GeoPoint, radius_km: float) -> PositionSnapshot:
        if not is_cell_center(center):
            raise UnavailableError(NAME, "area requests must use a grid cell centre")
        params = {"lat": f"{center.lat:.1f}", "lon": f"{center.lon:.1f}"}
        # No retries here: /api/area has already tried every source behind it.
        response = await send(self._client, "GET", self._url, source=NAME, params=params, retries=0)
        if response.status_code != httpx.codes.OK:
            raise UnavailableError(NAME, f"HTTP {response.status_code}")
        try:
            area = AreaResponse.model_validate_json(response.content)
        except ValidationError as exc:
            raise BadResponseError(NAME, "unexpected /api/area response") from exc
        if area.radius_km < radius_km:
            raise BadResponseError(NAME, "area smaller than requested")
        return PositionSnapshot(
            aircraft=tuple(a.to_aircraft() for a in area.aircraft),
            data_time=area.data_time,
            source=area.source,
        )
