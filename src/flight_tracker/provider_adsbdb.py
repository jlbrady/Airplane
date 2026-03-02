import json
from dataclasses import replace
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import urlopen

from flight_tracker.models import FlightSnapshot


class AdsbDbClient:
    def __init__(self, timeout_seconds: float = 15.0) -> None:
        self._timeout_seconds = timeout_seconds

    def enrich_routes_for_flights(self, flights: list[FlightSnapshot]) -> list[FlightSnapshot]:
        route_cache: dict[str, tuple[str, str, str]] = {}
        enriched: list[FlightSnapshot] = []

        for flight in flights:
            if (flight.departure_code and flight.destination_code) or not flight.callsign:
                enriched.append(flight)
                continue

            route = route_cache.get(flight.callsign)
            if route is None:
                route = self._lookup_route(flight.callsign)
                if route is not None:
                    route_cache[flight.callsign] = route

            if route is None:
                enriched.append(flight)
                continue

            origin_code, destination_code, destination_name = route
            enriched.append(
                replace(
                    flight,
                    departure_code=flight.departure_code or origin_code,
                    destination_code=flight.destination_code or destination_code,
                    destination_name=flight.destination_name or destination_name,
                )
            )

        return enriched

    def _lookup_route(self, callsign: str) -> tuple[str, str, str] | None:
        url = f"https://api.adsbdb.com/v0/callsign/{quote(callsign)}"
        try:
            with urlopen(url, timeout=self._timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            if exc.code == 404:
                return None
            return None
        except Exception:
            return None

        response = payload.get("response")
        if not isinstance(response, dict):
            return None
        flightroute = response.get("flightroute")
        if not isinstance(flightroute, dict):
            return None

        origin = flightroute.get("origin") if isinstance(flightroute.get("origin"), dict) else {}
        destination = (
            flightroute.get("destination")
            if isinstance(flightroute.get("destination"), dict)
            else {}
        )

        origin_code = str(origin.get("icao_code") or origin.get("iata_code") or "").strip()
        destination_code = str(
            destination.get("icao_code") or destination.get("iata_code") or ""
        ).strip()
        destination_name = str(destination.get("name") or "").strip()

        if not origin_code and not destination_code and not destination_name:
            return None
        return origin_code, destination_code, destination_name
