"""Response models for the HTTP API. Built from core dataclasses; the core never sees these."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from overhead.core.explain import explain_empty
from overhead.core.models import (
    Aircraft,
    Airline,
    Airport,
    GeoPoint,
    Route,
    Sighting,
    SkyReport,
)
from overhead.core.sky import compass_point
from overhead.providers.base import PositionSnapshot


class AirportOut(BaseModel):
    code: str = Field(description="IATA code if the airport has one, else ICAO.")
    icao: str | None
    iata: str | None
    name: str
    city: str | None
    country: str | None

    @classmethod
    def of(cls, a: Airport) -> AirportOut:
        return cls(
            code=a.code, icao=a.icao, iata=a.iata, name=a.name, city=a.city, country=a.country
        )


class AirlineOut(BaseModel):
    icao: str
    iata: str | None
    name: str

    @classmethod
    def of(cls, a: Airline) -> AirlineOut:
        return cls(icao=a.icao, iata=a.iata, name=a.name)


class RouteOut(BaseModel):
    origin: AirportOut
    destination: AirportOut
    source: str
    plausible: bool | None = Field(
        description="False when the plane is nowhere near this route: the callsign "
        "database may be out of date. Null when it could not be checked."
    )

    @classmethod
    def of(cls, r: Route) -> RouteOut:
        return cls(
            origin=AirportOut.of(r.origin),
            destination=AirportOut.of(r.destination),
            source=r.source,
            plausible=r.plausible,
        )


class AircraftOut(BaseModel):
    hex: str
    callsign: str | None
    registration: str | None
    type_code: str | None
    lat: float
    lon: float
    altitude_m: float | None
    on_ground: bool
    track_deg: float | None
    ground_speed_mps: float | None
    position_age_s: float

    @classmethod
    def of(cls, a: Aircraft) -> AircraftOut:
        return cls(
            hex=a.hex,
            callsign=a.callsign,
            registration=a.registration,
            type_code=a.type_code,
            lat=a.position.lat,
            lon=a.position.lon,
            altitude_m=a.altitude_m,
            on_ground=a.on_ground,
            track_deg=a.track_deg,
            ground_speed_mps=a.ground_speed_mps,
            position_age_s=a.position_age_s,
        )

    def to_aircraft(self) -> Aircraft:
        return Aircraft(
            hex=self.hex,
            callsign=self.callsign,
            position=GeoPoint(self.lat, self.lon),
            altitude_m=self.altitude_m,
            on_ground=self.on_ground,
            track_deg=self.track_deg,
            ground_speed_mps=self.ground_speed_mps,
            registration=self.registration,
            type_code=self.type_code,
            position_age_s=self.position_age_s,
        )


class FlightOut(AircraftOut):
    distance_km: float
    bearing_deg: float
    compass: str = Field(description="Eight-point compass direction from the observer.")
    elevation_deg: float | None = Field(description="Degrees above the horizon.")
    airline: AirlineOut | None
    route: RouteOut | None

    @classmethod
    def from_sighting(cls, s: Sighting) -> FlightOut:
        return cls(
            **AircraftOut.of(s.aircraft).model_dump(),
            distance_km=round(s.distance_km, 3),
            bearing_deg=round(s.bearing_deg, 1),
            compass=compass_point(s.bearing_deg),
            elevation_deg=None if s.elevation_deg is None else round(s.elevation_deg, 1),
            airline=AirlineOut.of(s.airline) if s.airline else None,
            route=RouteOut.of(s.route) if s.route else None,
        )


class ViewOut(BaseModel):
    lat: float
    lon: float
    bearing_deg: float
    fov_deg: float
    radius_km: float


class DiagnosticsOut(BaseModel):
    total: int
    on_ground: int
    stale: int
    too_far: int
    outside_view: int
    below_horizon: int
    in_range: int
    shown: int


class DataOut(BaseModel):
    source: str
    kind: Literal["live", "demo"]
    data_time: datetime
    fetched_at: datetime
    fallback_reason: str | None
    retry_after_s: int | None


class VisibleResponse(BaseModel):
    view: ViewOut
    flights: list[FlightOut]
    diagnostics: DiagnosticsOut
    message: str | None = Field(description="Why nothing matched, when nothing did.")
    data: DataOut

    @classmethod
    def of(cls, r: SkyReport) -> VisibleResponse:
        d, f, v = r.diagnostics, r.freshness, r.view
        return cls(
            view=ViewOut(
                lat=v.position.lat,
                lon=v.position.lon,
                bearing_deg=v.bearing_deg,
                fov_deg=v.fov_deg,
                radius_km=v.radius_km,
            ),
            flights=[FlightOut.from_sighting(s) for s in r.sightings],
            diagnostics=DiagnosticsOut(
                total=d.total,
                on_ground=d.on_ground,
                stale=d.stale,
                too_far=d.too_far,
                outside_view=d.outside_view,
                below_horizon=d.below_horizon,
                in_range=d.in_range,
                shown=d.shown,
            ),
            message=None if r.sightings else explain_empty(d),
            data=DataOut(
                source=f.source,
                kind=f.kind.value,
                data_time=f.data_time,
                fetched_at=f.fetched_at,
                fallback_reason=f.fallback_reason,
                retry_after_s=f.retry_after_s,
            ),
        )


class AreaResponse(BaseModel):
    """Raw aircraft around a grid cell: the shared upstream fetch behind /api/visible."""

    lat: float
    lon: float
    radius_km: float
    source: str
    data_time: datetime
    aircraft: list[AircraftOut]

    @classmethod
    def of(cls, lat: float, lon: float, radius_km: float, s: PositionSnapshot) -> AreaResponse:
        return cls(
            lat=lat,
            lon=lon,
            radius_km=radius_km,
            source=s.source,
            data_time=s.data_time,
            aircraft=[AircraftOut.of(a) for a in s.aircraft],
        )


class ErrorDetail(BaseModel):
    code: Literal["invalid_request", "rate_limited", "upstream_unavailable", "internal_error"]
    message: str
    retry_after_s: int | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail
