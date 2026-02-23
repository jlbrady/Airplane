from dataclasses import dataclass


@dataclass(frozen=True)
class ObserverLocation:
    address: str
    latitude: float
    longitude: float
    view_bearing_degrees: float


@dataclass(frozen=True)
class VisibilityFilter:
    max_distance_km: float
    view_half_angle_degrees: float
    min_altitude_m: float


@dataclass(frozen=True)
class ApiSettings:
    provider_name: str
    base_url: str
    timeout_seconds: float


DEFAULT_OBSERVER = ObserverLocation(
    address="50 Causeway St, Boston, MA",
    latitude=42.365833,
    longitude=-71.061944,
    view_bearing_degrees=20.0,
)

DEFAULT_VISIBILITY = VisibilityFilter(
    max_distance_km=35.0,
    view_half_angle_degrees=40.0,
    min_altitude_m=300.0,
)

DEFAULT_API = ApiSettings(
    provider_name="aviationstack",
    base_url="http://api.aviationstack.com/v1",
    timeout_seconds=15.0,
)
