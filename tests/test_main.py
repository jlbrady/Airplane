from flight_tracker.main import describe_observer, format_visible_flight_line


def test_describe_observer_contains_base_location() -> None:
    description = describe_observer()
    assert "50 Causeway St, Boston, MA" in description
    assert "42.365833" in description
    assert "-71.061944" in description
    assert "20.0" in description


def test_format_visible_flight_line() -> None:
    line = format_visible_flight_line("AAL123", "KBOS", "KJFK", 12.34)
    assert line == "AAL123: KBOS -> KJFK (12.3 km)"
