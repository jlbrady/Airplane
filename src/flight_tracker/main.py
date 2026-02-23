from flight_tracker.provider_aviationstack import AviationstackClient, FlightApiError
from flight_tracker.settings import DEFAULT_API, DEFAULT_OBSERVER, DEFAULT_VISIBILITY
from flight_tracker.tracker import filter_visible_flights


def describe_observer() -> str:
    return (
        f"Observer: {DEFAULT_OBSERVER.address} "
        f"(lat={DEFAULT_OBSERVER.latitude}, lon={DEFAULT_OBSERVER.longitude}), "
        f"view bearing={DEFAULT_OBSERVER.view_bearing_degrees} degrees"
    )


def format_visible_flight_line(
    callsign: str,
    origin: str,
    destination: str,
    distance_km: float,
) -> str:
    return f"{callsign}: {origin} -> {destination} ({distance_km:.1f} km)"


def main() -> None:
    print(describe_observer())
    print("Fetching active flights...")

    try:
        client = AviationstackClient(DEFAULT_API)
        flights = client.fetch_active_boston_flights()
        visible = filter_visible_flights(flights, DEFAULT_OBSERVER, DEFAULT_VISIBILITY)
    except FlightApiError as exc:
        print(f"Error: {exc}")
        print("Set a valid API key in constants.py or AVIATIONSTACK_API_KEY.")
        return
    except Exception as exc:
        print(f"Unexpected error while loading flights: {exc}")
        return

    if not visible:
        print("No matching airborne flights in your viewing cone right now.")
        return

    print("Visible flights (origin -> destination):")
    for item in visible:
        origin = item.flight.departure_code or "UNKNOWN"
        destination = item.flight.destination_code or item.flight.destination_name or "UNKNOWN"
        print(
            format_visible_flight_line(
                callsign=item.flight.callsign,
                origin=origin,
                destination=destination,
                distance_km=item.distance_km,
            )
        )


if __name__ == "__main__":
    main()
