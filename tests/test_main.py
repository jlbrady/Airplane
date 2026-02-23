from flight_tracker.main import describe_observer, format_visible_flight_line
from flight_tracker.settings import DEFAULT_OBSERVER_KEY, get_observer


def test_describe_observer_contains_base_location() -> None:
    description = describe_observer()
    assert DEFAULT_OBSERVER_KEY in description
    assert "50 Causeway St, Boston, MA" in description
    assert "42.365833" in description
    assert "-71.061944" in description
    assert "20.0" in description


def test_format_visible_flight_line() -> None:
    line = format_visible_flight_line("AAL123", "KBOS", "KJFK", 12.34)
    assert line == "AAL123: KBOS -> KJFK (12.3 km)"


def test_allen_profile_uses_20_degree_bearing() -> None:
    allen = get_observer("allen_arrowhead")
    assert allen.address == "418 Arrowhead Dr, Allen, TX"
    assert allen.view_bearing_degrees == 20.0
