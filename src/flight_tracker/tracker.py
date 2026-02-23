from dataclasses import dataclass

from flight_tracker.geo import angular_difference_degrees, haversine_km, initial_bearing_degrees
from flight_tracker.models import FlightSnapshot
from flight_tracker.settings import ObserverLocation, VisibilityFilter


@dataclass(frozen=True)
class VisibleFlight:
    flight: FlightSnapshot
    distance_km: float
    bearing_from_observer: float


def filter_visible_flights(
    flights: list[FlightSnapshot],
    observer: ObserverLocation,
    visibility: VisibilityFilter,
) -> list[VisibleFlight]:
    visible: list[VisibleFlight] = []
    for flight in flights:
        if flight.is_ground:
            continue
        if flight.altitude_m < visibility.min_altitude_m:
            continue

        distance = haversine_km(
            observer.latitude,
            observer.longitude,
            flight.latitude,
            flight.longitude,
        )
        if distance > visibility.max_distance_km:
            continue

        bearing = initial_bearing_degrees(
            observer.latitude,
            observer.longitude,
            flight.latitude,
            flight.longitude,
        )
        off_axis = angular_difference_degrees(observer.view_bearing_degrees, bearing)
        if off_axis > visibility.view_half_angle_degrees:
            continue

        visible.append(
            VisibleFlight(
                flight=flight,
                distance_km=distance,
                bearing_from_observer=bearing,
            )
        )

    visible.sort(key=lambda item: item.distance_km)
    return visible
