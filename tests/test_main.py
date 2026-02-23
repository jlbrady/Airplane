from flight_tracker.main import describe_observer


def test_describe_observer_contains_base_location() -> None:
    description = describe_observer()
    assert "50 Causeway St, Boston, MA" in description
    assert "42.365833" in description
    assert "-71.061944" in description
    assert "20.0" in description
