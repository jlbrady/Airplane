"""Domain types. Plain frozen dataclasses: no I/O, no framework types."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


@dataclass(frozen=True, slots=True)
class GeoPoint:
    """A WGS84 position in decimal degrees."""

    lat: float
    lon: float


@dataclass(frozen=True, slots=True)
class Aircraft:
    """One aircraft as reported by a live position source."""

    hex: str
    """24-bit ICAO address, lowercase hex (a leading ``~`` marks a non-ICAO address)."""
    callsign: str | None
    position: GeoPoint
    altitude_m: float | None
    """Best available altitude above mean sea level: GNSS when reported, else barometric."""
    on_ground: bool
    track_deg: float | None
    """Direction of travel over the ground, degrees from true north. None if not reported."""
    ground_speed_mps: float | None = None
    registration: str | None = None
    type_code: str | None = None
    position_age_s: float = 0.0
    """Seconds between the position fix and the snapshot time."""


@dataclass(frozen=True, slots=True)
class Airport:
    icao: str | None
    iata: str | None
    name: str
    city: str | None = None
    country: str | None = None
    position: GeoPoint | None = None

    @property
    def code(self) -> str:
        """The code people recognise: IATA if there is one, else ICAO."""
        return self.iata or self.icao or "?"


@dataclass(frozen=True, slots=True)
class Airline:
    icao: str
    name: str
    iata: str | None = None


@dataclass(frozen=True, slots=True)
class Route:
    """A scheduled origin and destination for a callsign, from a single source."""

    origin: Airport
    destination: Airport
    source: str
    airline: Airline | None = None
    """The operating airline, when the route source names one."""
    plausible: bool | None = None
    """Whether the aircraft's position fits this route. None when it could not be checked."""


@dataclass(frozen=True, slots=True)
class ViewParams:
    """Where the observer stands and which part of the sky they are looking at."""

    position: GeoPoint
    bearing_deg: float
    """Centre of the view, degrees from true north."""
    fov_deg: float
    """Full width of the view cone in degrees; 360 means every direction."""
    radius_km: float


@dataclass(frozen=True, slots=True)
class Sighting:
    """An aircraft the observer could be looking at, with where to find it in the sky."""

    aircraft: Aircraft
    distance_km: float
    """Ground distance from the observer."""
    bearing_deg: float
    """Direction from the observer, degrees from true north."""
    elevation_deg: float | None
    """Angle above the horizon. None when the aircraft reports no altitude."""
    airline: Airline | None = None
    route: Route | None = None


@dataclass(frozen=True, slots=True)
class Diagnostics:
    """How many aircraft each filter removed, so an empty result can explain itself."""

    total: int = 0
    on_ground: int = 0
    stale: int = 0
    too_far: int = 0
    outside_view: int = 0
    below_horizon: int = 0

    @property
    def in_range(self) -> int:
        """Airborne aircraft with a recent position inside the radius."""
        return self.total - self.on_ground - self.stale - self.too_far

    @property
    def shown(self) -> int:
        return self.in_range - self.outside_view - self.below_horizon


class SourceKind(StrEnum):
    LIVE = "live"
    DEMO = "demo"


@dataclass(frozen=True, slots=True)
class Freshness:
    """Where the positions came from and how old they are."""

    source: str
    kind: SourceKind
    data_time: datetime
    """When the upstream source produced the snapshot (UTC)."""
    fetched_at: datetime
    """When this service received it (UTC)."""
    fallback_reason: str | None = None
    """Why the preferred live source was not used, in plain words."""
    retry_after_s: int | None = None
    """When the preferred source said to try again, if it said."""


@dataclass(frozen=True, slots=True)
class SkyReport:
    """Everything one request returns."""

    view: ViewParams
    sightings: tuple[Sighting, ...]
    diagnostics: Diagnostics
    freshness: Freshness
