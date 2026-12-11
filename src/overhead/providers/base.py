"""Interfaces every data source implements, and the errors they raise.

Sources raise only these errors for upstream trouble. Callers decide what degrades:
the service falls back to the next position source, and treats a failed route lookup
as "no route" for that one flight.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from overhead.core.models import Aircraft, GeoPoint, Route, SourceKind


class UpstreamError(Exception):
    """An upstream data source could not answer."""

    def __init__(self, source: str, detail: str) -> None:
        super().__init__(f"{source}: {detail}")
        self.source = source
        self.detail = detail


class UnavailableError(UpstreamError):
    """Network failure, timeout, blocked connection or a server error."""


class RateLimitedError(UpstreamError):
    """The source refused because a quota was used up."""

    def __init__(self, source: str, detail: str, retry_after_s: int | None = None) -> None:
        super().__init__(source, detail)
        self.retry_after_s = retry_after_s


class BadResponseError(UpstreamError):
    """The source answered with something this code does not understand."""


@dataclass(frozen=True, slots=True)
class PositionSnapshot:
    aircraft: tuple[Aircraft, ...]
    data_time: datetime
    """When the source produced the data (UTC)."""
    source: str
    kind: SourceKind = SourceKind.LIVE
    skipped: int = 0
    """Rows dropped because they had no position or could not be parsed."""


class PositionSource(Protocol):
    """Live aircraft positions around a point."""

    @property
    def name(self) -> str: ...

    async def nearby(self, center: GeoPoint, radius_km: float) -> PositionSnapshot:
        """Aircraft within at least ``radius_km`` of ``center`` (more is fine)."""
        ...


class RouteSource(Protocol):
    """Callsign to scheduled route."""

    @property
    def name(self) -> str: ...

    async def route_for(self, callsign: str) -> Route | None:
        """The route flown under ``callsign``, or None if the source does not know it."""
        ...
