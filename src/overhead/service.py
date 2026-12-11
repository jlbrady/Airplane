"""The one place that turns a view request into a SkyReport: fetch, filter, enrich.

What degrades, and how:

- A position source that fails (blocked, down, rate limited, unreadable) is logged and
  the next one is tried. If all fail, labelled demo data is served when enabled;
  otherwise ``NoLiveDataError`` is raised for the caller to report.
- A route lookup that fails leaves that one flight without a route. Lookups share a
  time budget, so a slow route source cannot hold up the whole answer.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Protocol

from overhead.core.area import AREA_RADIUS_KM, MAX_RADIUS_KM, cell_center
from overhead.core.geo import haversine_km
from overhead.core.models import (
    Airline,
    Airport,
    Freshness,
    GeoPoint,
    Route,
    Sighting,
    SkyReport,
    ViewParams,
)
from overhead.core.routes import (
    airline_designator,
    check_plausibility,
    choose_route,
    fill_route,
    find_airline,
)
from overhead.core.visibility import find_sightings
from overhead.providers.base import (
    BadResponseError,
    PositionSnapshot,
    PositionSource,
    RateLimitedError,
    RouteSource,
    UpstreamError,
)

log = logging.getLogger(__name__)


class NoLiveDataError(Exception):
    """Every live position source failed and demo fallback is off."""

    def __init__(self, errors: Sequence[UpstreamError]) -> None:
        super().__init__("; ".join(str(e) for e in errors) or "no position sources configured")
        self.errors = tuple(errors)

    @property
    def retry_after_s(self) -> int | None:
        return retry_after_from(self.errors)


class DemoSource(PositionSource, Protocol):
    """A position source that also says where its recording was made."""

    @property
    def center(self) -> GeoPoint: ...


@dataclass
class SkyService:
    positions: Sequence[PositionSource]
    routes: Sequence[RouteSource]
    airports: Mapping[str, Airport]
    airlines: Mapping[str, Airline]
    demo_positions: DemoSource | None = None
    demo_routes: Sequence[RouteSource] = ()
    max_concurrent_lookups: int = 6
    route_lookup_budget_s: float = 6.0
    clock: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))

    async def look(self, view: ViewParams) -> SkyReport:
        snapshot, errors = await self._fetch_live(view)
        route_sources = self.routes
        reason: str | None = None  # a backup live source is still live: nothing to explain
        retry_after: int | None = None

        if snapshot is None:
            if self.demo_positions is None:
                raise NoLiveDataError(errors)
            snapshot = await self.demo_positions.nearby(view.position, view.radius_km)
            route_sources = self.demo_routes
            retry_after = retry_after_from(errors)
            reason = describe_failure(errors[0]) if errors else "Live data is not set up."
            demo_center = self.demo_positions.center
            if haversine_km(view.position, demo_center) > view.radius_km:
                view = replace(view, position=demo_center)
                reason += " Showing a recorded example over Boston instead."
            else:
                reason += " Showing a recorded example instead."

        sightings, diagnostics = find_sightings(snapshot.aircraft, view)
        enriched = await self._enrich(sightings, route_sources)
        return SkyReport(
            view=view,
            sightings=tuple(enriched),
            diagnostics=diagnostics,
            freshness=Freshness(
                source=snapshot.source,
                kind=snapshot.kind,
                data_time=snapshot.data_time,
                fetched_at=self.clock(),
                fallback_reason=reason,
                retry_after_s=retry_after,
            ),
        )

    async def _fetch_live(
        self, view: ViewParams
    ) -> tuple[PositionSnapshot | None, list[UpstreamError]]:
        if view.radius_km > MAX_RADIUS_KM:
            msg = f"radius_km must be at most {MAX_RADIUS_KM:g}"
            raise ValueError(msg)
        return await fetch_first(self.positions, cell_center(view.position), AREA_RADIUS_KM)

    async def _enrich(
        self, sightings: list[Sighting], sources: Sequence[RouteSource]
    ) -> list[Sighting]:
        callsigns = {
            s.aircraft.callsign.strip().upper()
            for s in sightings
            if s.aircraft.callsign and airline_designator(s.aircraft.callsign)
        }
        routes = await self._lookup_routes(sorted(callsigns), sources) if sources else {}

        enriched: list[Sighting] = []
        for s in sightings:
            callsign = (s.aircraft.callsign or "").strip().upper()
            route = routes.get(callsign)
            if route is not None:
                route = check_plausibility(fill_route(route, self.airports), s.aircraft.position)
            airline = find_airline(callsign, self.airlines) or (route.airline if route else None)
            enriched.append(replace(s, route=route, airline=airline))
        return enriched

    async def _lookup_routes(
        self, callsigns: Sequence[str], sources: Sequence[RouteSource]
    ) -> dict[str, Route]:
        limit = asyncio.Semaphore(self.max_concurrent_lookups)
        rate_limited: set[str] = set()

        async def lookup(callsign: str) -> Route | None:
            async with limit:
                for source in sources:
                    if source.name in rate_limited:
                        continue
                    try:
                        route = await source.route_for(callsign)
                    except RateLimitedError as exc:
                        log.warning("route source rate limited, skipping for now: %s", exc)
                        rate_limited.add(source.name)
                        continue
                    except UpstreamError as exc:
                        log.warning("route lookup failed for %s: %s", callsign, exc)
                        continue
                    if (chosen := choose_route([route])) is not None:
                        return chosen
                return None

        tasks = {callsign: asyncio.create_task(lookup(callsign)) for callsign in callsigns}
        if not tasks:
            return {}
        _, pending = await asyncio.wait(tasks.values(), timeout=self.route_lookup_budget_s)
        for task in pending:
            task.cancel()
        if pending:
            log.warning("route lookups over budget; %d left without a route", len(pending))
            await asyncio.gather(*pending, return_exceptions=True)
        return {
            callsign: route
            for callsign, task in tasks.items()
            if task not in pending and (route := task.result()) is not None
        }


async def fetch_first(
    sources: Sequence[PositionSource], center: GeoPoint, radius_km: float
) -> tuple[PositionSnapshot | None, list[UpstreamError]]:
    """Ask each source in turn; the first answer wins. Failures are logged and returned."""
    errors: list[UpstreamError] = []
    for source in sources:
        try:
            return await source.nearby(center, radius_km), errors
        except UpstreamError as exc:
            log.warning("position source failed: %s", exc)
            errors.append(exc)
    return None, errors


def describe_failure(error: UpstreamError) -> str:
    """One calm sentence about why live data is missing, for people, not logs."""
    if isinstance(error, RateLimitedError):
        return "The live feed has reached its request limit."
    if isinstance(error, BadResponseError):
        return "The live feed sent data we could not read."
    return "The live feed is not responding."


def retry_after_from(errors: Sequence[UpstreamError]) -> int | None:
    for error in errors:
        if isinstance(error, RateLimitedError) and error.retry_after_s is not None:
            return error.retry_after_s
    return None
