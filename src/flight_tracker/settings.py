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


OBSERVER_LOCATIONS: dict[str, ObserverLocation] = {
    "boston_causeway": ObserverLocation(
        address="50 Causeway St, Boston, MA",
        latitude=42.365833,
        longitude=-71.061944,
        view_bearing_degrees=20.0,
    ),
    "allen_arrowhead": ObserverLocation(
        address="418 Arrowhead Dr, Allen, TX",
        latitude=33.099048,
        longitude=-96.670651,
        view_bearing_degrees=20.0,
    ),
}

DEFAULT_OBSERVER_KEY = "boston_causeway"
DEFAULT_OBSERVER = OBSERVER_LOCATIONS[DEFAULT_OBSERVER_KEY]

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


def get_observer(location_key: str | None = None) -> ObserverLocation:
    key = location_key or DEFAULT_OBSERVER_KEY
    if key not in OBSERVER_LOCATIONS:
        valid = ", ".join(sorted(OBSERVER_LOCATIONS))
        raise ValueError(f"Unknown location '{key}'. Valid locations: {valid}")
    return OBSERVER_LOCATIONS[key]
