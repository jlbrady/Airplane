import argparse
from dataclasses import replace

from flight_tracker.provider_aviationstack import AviationstackClient, FlightApiError
from flight_tracker.settings import (
    DEFAULT_API,
    DEFAULT_OBSERVER_KEY,
    DEFAULT_VISIBILITY,
    OBSERVER_LOCATIONS,
    get_observer,
)
from flight_tracker.tracker import filter_visible_flights


def describe_observer(location_key: str = DEFAULT_OBSERVER_KEY) -> str:
    observer = get_observer(location_key)
    return (
        f"Observer [{location_key}]: {observer.address} "
        f"(lat={observer.latitude}, lon={observer.longitude}), "
        f"view bearing={observer.view_bearing_degrees} degrees"
    )


def format_visible_flight_line(
    callsign: str,
    origin: str,
    destination: str,
    distance_km: float,
) -> str:
    return f"{callsign}: {origin} -> {destination} ({distance_km:.1f} km)"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Track visible flights by observer viewpoint.")
    parser.add_argument(
        "--location",
        default=DEFAULT_OBSERVER_KEY,
        choices=sorted(OBSERVER_LOCATIONS.keys()),
        help="Saved observer location profile.",
    )
    parser.add_argument(
        "--max-distance-km",
        type=float,
        default=DEFAULT_VISIBILITY.max_distance_km,
        help="Visibility radius in kilometers.",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=3,
        help="Number of aviationstack pages to query (100 flights/page).",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    observer = get_observer(args.location)
    visibility = replace(DEFAULT_VISIBILITY, max_distance_km=args.max_distance_km)

    print(describe_observer(args.location))
    print("Fetching active flights...")

    try:
        client = AviationstackClient(DEFAULT_API)
        flights = client.fetch_active_flights(max_pages=args.max_pages)
        visible = filter_visible_flights(flights, observer, visibility)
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
