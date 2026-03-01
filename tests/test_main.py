from flight_tracker.main import describe_observer, enrich_visible_routes, format_visible_flight_line
from flight_tracker.models import FlightSnapshot
from flight_tracker.settings import DEFAULT_OBSERVER
from flight_tracker.tracker import VisibleFlight


def test_describe_observer_contains_base_location() -> None:
    description = describe_observer()
    assert DEFAULT_OBSERVER.address in description
    assert str(DEFAULT_OBSERVER.latitude) in description
    assert str(DEFAULT_OBSERVER.longitude) in description
    assert str(DEFAULT_OBSERVER.view_bearing_degrees) in description


def test_format_visible_flight_line() -> None:
    line = format_visible_flight_line("AAL123", "KBOS", "KJFK", 12.34)
    assert line == "AAL123: KBOS -> KJFK (12.3 km)"


def test_enrich_visible_routes_fills_unknown_routes() -> None:
    class StubClient:
        def enrich_routes_for_flights(self, flights: list[FlightSnapshot]) -> list[FlightSnapshot]:
            return [
                FlightSnapshot(
                    **{
                        **flight.__dict__,
                        "departure_code": "KBOS",
                        "destination_code": "KJFK",
                    }
                )
                for flight in flights
            ]

    visible = [
        VisibleFlight(
            flight=FlightSnapshot(
                callsign="AAL123",
                airline="American Airlines",
                flight_number="123",
                latitude=42.4,
                longitude=-71.0,
                altitude_m=500.0,
                heading_degrees=30.0,
                is_ground=False,
                departure_code="",
                destination_code="",
                destination_name="",
                status="airborne",
                icao24="abc123",
            ),
            distance_km=5.0,
            bearing_from_observer=20.0,
        )
    ]

    enriched = enrich_visible_routes(StubClient(), visible)
    assert enriched[0].flight.departure_code == "KBOS"
    assert enriched[0].flight.destination_code == "KJFK"
