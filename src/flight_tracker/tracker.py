from dataclasses import dataclass

from flight_tracker.geo import angular_difference_degrees, haversine_km, initial_bearing_degrees
from flight_tracker.models import FlightSnapshot
from flight_tracker.settings import ObserverLocation, VisibilityFilter


@dataclass(frozen=True)
class VisibleFlight:
    flight: FlightSnapshot
    distance_km: float
    bearing_from_observer: float


@dataclass(frozen=True)
class VisibilityDiagnostics:
    total_flights: int
    excluded_ground: int
    excluded_distance: int
    excluded_angle: int


def filter_visible_flights(
    flights: list[FlightSnapshot],
    observer: ObserverLocation,
    visibility: VisibilityFilter,
) -> list[VisibleFlight]:
    visible, _ = analyze_visible_flights(flights, observer, visibility)
    return visible


def analyze_visible_flights(
    flights: list[FlightSnapshot],
    observer: ObserverLocation,
    visibility: VisibilityFilter,
) -> tuple[list[VisibleFlight], VisibilityDiagnostics]:
    visible: list[VisibleFlight] = []
    excluded_ground = 0
    excluded_distance = 0
    excluded_angle = 0
    for flight in flights:
        if flight.is_ground:
            excluded_ground += 1
            continue

        distance = haversine_km(
            observer.latitude,
            observer.longitude,
            flight.latitude,
            flight.longitude,
        )
        if distance > visibility.max_distance_km:
            excluded_distance += 1
            continue

        bearing = initial_bearing_degrees(
            observer.latitude,
            observer.longitude,
            flight.latitude,
            flight.longitude,
        )
        off_axis = angular_difference_degrees(observer.view_bearing_degrees, bearing)
        if off_axis > visibility.view_half_angle_degrees:
            excluded_angle += 1
            continue

        visible.append(
            VisibleFlight(
                flight=flight,
                distance_km=distance,
                bearing_from_observer=bearing,
            )
        )

    visible.sort(key=lambda item: item.distance_km)
    return (
        visible,
        VisibilityDiagnostics(
            total_flights=len(flights),
            excluded_ground=excluded_ground,
            excluded_distance=excluded_distance,
            excluded_angle=excluded_angle,
        ),
    )
