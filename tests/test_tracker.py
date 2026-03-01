from flight_tracker.models import FlightSnapshot
from flight_tracker.settings import DEFAULT_OBSERVER, DEFAULT_VISIBILITY
from flight_tracker.tracker import analyze_visible_flights, filter_visible_flights


def test_filter_visible_flights_excludes_ground_and_off_axis() -> None:
    airborne_visible = FlightSnapshot(
        callsign="AAL101",
        airline="American Airlines",
        flight_number="101",
        latitude=42.55,
        longitude=-70.95,
        altitude_m=1200.0,
        heading_degrees=200.0,
        is_ground=False,
        departure_code="KBOS",
        destination_code="KORD",
        destination_name="Chicago O'Hare International Airport",
    )
    ground_flight = FlightSnapshot(
        callsign="DAL202",
        airline="Delta Air Lines",
        flight_number="202",
        latitude=42.36,
        longitude=-71.00,
        altitude_m=0.0,
        heading_degrees=150.0,
        is_ground=True,
        departure_code="KBOS",
        destination_code="KATL",
        destination_name="Hartsfield-Jackson Atlanta International Airport",
    )
    off_axis_flight = FlightSnapshot(
        callsign="JBU303",
        airline="JetBlue",
        flight_number="303",
        latitude=42.00,
        longitude=-71.95,
        altitude_m=1500.0,
        heading_degrees=100.0,
        is_ground=False,
        departure_code="KBOS",
        destination_code="KMCO",
        destination_name="Orlando International Airport",
    )

    result = filter_visible_flights(
        [airborne_visible, ground_flight, off_axis_flight],
        DEFAULT_OBSERVER,
        DEFAULT_VISIBILITY,
    )
    assert len(result) == 1
    assert result[0].flight.callsign == "AAL101"


def test_analyze_visible_flights_reports_exclusion_reasons() -> None:
    ground_flight = FlightSnapshot(
        callsign="DAL202",
        airline="Delta Air Lines",
        flight_number="202",
        latitude=42.36,
        longitude=-71.00,
        altitude_m=0.0,
        heading_degrees=150.0,
        is_ground=True,
        departure_code="KBOS",
        destination_code="KATL",
        destination_name="Hartsfield-Jackson Atlanta International Airport",
    )
    off_axis_flight = FlightSnapshot(
        callsign="JBU303",
        airline="JetBlue",
        flight_number="303",
        latitude=42.00,
        longitude=-71.95,
        altitude_m=1500.0,
        heading_degrees=100.0,
        is_ground=False,
        departure_code="KBOS",
        destination_code="KMCO",
        destination_name="Orlando International Airport",
    )

    visible, diagnostics = analyze_visible_flights(
        [ground_flight, off_axis_flight],
        DEFAULT_OBSERVER,
        DEFAULT_VISIBILITY,
    )
    assert visible == []
    assert diagnostics.total_flights == 2
    assert diagnostics.excluded_ground == 1
    assert diagnostics.excluded_distance == 0
    assert diagnostics.excluded_angle == 1
