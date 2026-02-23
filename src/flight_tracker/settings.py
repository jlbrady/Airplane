from dataclasses import dataclass


@dataclass(frozen=True)
class ObserverLocation:
    address: str
    latitude: float
    longitude: float
    view_bearing_degrees: float


DEFAULT_OBSERVER = ObserverLocation(
    address="50 Causeway St, Boston, MA",
    latitude=42.365833,
    longitude=-71.061944,
    view_bearing_degrees=20.0,
)
