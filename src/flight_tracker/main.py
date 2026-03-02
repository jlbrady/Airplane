import argparse
from dataclasses import replace
from datetime import timezone

from flight_tracker.provider_adsbdb import AdsbDbClient
from flight_tracker.provider_opensky import FlightApiError, OpenSkyClient
from flight_tracker.settings import (
    DEFAULT_API,
    DEFAULT_OBSERVER,
    DEFAULT_VISIBILITY,
)
from flight_tracker.tracker import VisibleFlight, analyze_visible_flights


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


def enrich_visible_routes(client: OpenSkyClient, flights: list[VisibleFlight]) -> list[VisibleFlight]:
    snapshots = [item.flight for item in flights]
    enriched = client.enrich_routes_for_flights(snapshots)
    return [
        replace(item, flight=enriched[index])
        for index, item in enumerate(flights)
    ]


def format_rate_limit_line(client: OpenSkyClient) -> list[str]:
    status = client.rate_limit_status
    total_allowed = (
        "NOT PROVIDED BY OPENSKY" if status.total_allowed is None else str(status.total_allowed)
    )
    remaining = "UNKNOWN" if status.remaining is None else str(status.remaining)

    if status.resets_at is not None:
        reset_text = status.resets_at.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    else:
        reset_text = status.reset_note or "NOT PROVIDED BY OPENSKY"

    return [
        f"OpenSky total requests allowed: {total_allowed}",
        f"OpenSky requests remaining: {remaining}",
        f"OpenSky rate limit resets: {reset_text}",
    ]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Track visible flights by observer viewpoint.")
    parser.add_argument(
        "--max-distance-km",
        type=float,
        default=DEFAULT_VISIBILITY.max_distance_km,
        help="Visibility radius in kilometers.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    visibility = replace(DEFAULT_VISIBILITY, max_distance_km=args.max_distance_km)

    print(describe_observer())
    print("Fetching nearby flights from OpenSky...")

    try:
        client = OpenSkyClient(DEFAULT_API)
        flights = client.fetch_nearby_flights(DEFAULT_OBSERVER, visibility.max_distance_km)
        visible, diagnostics = analyze_visible_flights(flights, DEFAULT_OBSERVER, visibility)
        if visible:
            adsbdb_client = AdsbDbClient(timeout_seconds=DEFAULT_API.timeout_seconds)
            visible = [
                replace(item, flight=flight)
                for item, flight in zip(
                    visible,
                    adsbdb_client.enrich_routes_for_flights([item.flight for item in visible]),
                    strict=True,
                )
            ]
            visible = enrich_visible_routes(client, visible)
    except FlightApiError as exc:
        print(f"Error: {exc}")
        return
    except Exception as exc:
        print(f"Unexpected error while loading flights: {exc}")
        return

    for line in format_rate_limit_line(client):
        print(line)

    if not visible:
        print("No matching flights were found in the nearby airspace query.")
        print(
            "Sample details: "
            f"fetched={diagnostics.total_flights}, "
            f"ground={diagnostics.excluded_ground}, "
            f"too_far={diagnostics.excluded_distance}, "
            f"outside_angle={diagnostics.excluded_angle}"
        )
        print(
            "This usually means there was no airborne traffic in the current radius/cone, "
            "or the visible plane was outside the current distance or angle thresholds."
        )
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
