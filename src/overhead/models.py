from dataclasses import dataclass


@dataclass(frozen=True)
class FlightSnapshot:
    callsign: str
    airline: str
    flight_number: str
    latitude: float
    longitude: float
    altitude_m: float
    heading_degrees: float
    is_ground: bool
    departure_code: str
    destination_code: str
    destination_name: str
    status: str = ""
    icao24: str = ""
