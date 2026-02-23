import json
import os
from typing import Any
from urllib.parse import urlencode
from urllib.request import urlopen

from flight_tracker.constants import AVIATIONSTACK_API_KEY
from flight_tracker.models import FlightSnapshot
from flight_tracker.settings import ApiSettings


class FlightApiError(RuntimeError):
    pass


class AviationstackClient:
    def __init__(self, settings: ApiSettings, api_key: str | None = None) -> None:
        self._settings = settings
        self._api_key = api_key or os.getenv("AVIATIONSTACK_API_KEY", AVIATIONSTACK_API_KEY)
        if not self._api_key:
            raise FlightApiError("Missing Aviationstack API key.")

    def fetch_active_flights(self, max_pages: int = 3, page_limit: int = 100) -> list[FlightSnapshot]:
        by_identity: dict[str, FlightSnapshot] = {}
        for page in range(max_pages):
            offset = page * page_limit
            page_flights = self._get_flights(
                {
                    "flight_status": "active",
                    "limit": str(page_limit),
                    "offset": str(offset),
                }
            )
            if not page_flights:
                break
            for flight in page_flights:
                identity = f"{flight.callsign}|{flight.departure_code}|{flight.destination_code}"
                by_identity[identity] = flight
        return list(by_identity.values())

    def _get_flights(self, extra_params: dict[str, str]) -> list[FlightSnapshot]:
        params = {"access_key": self._api_key}
        params.update(extra_params)
        url = f"{self._settings.base_url}/flights?{urlencode(params)}"
        with urlopen(url, timeout=self._settings.timeout_seconds) as response:
            payload = json.loads(response.read().decode("utf-8"))

        if "error" in payload:
            detail = payload["error"]
            raise FlightApiError(f"API error: {detail}")

        data = payload.get("data")
        if not isinstance(data, list):
            raise FlightApiError("Unexpected response shape from aviationstack.")

        snapshots: list[FlightSnapshot] = []
        for item in data:
            snapshot = self._parse_flight(item)
            if snapshot is not None:
                snapshots.append(snapshot)
        return snapshots

    def _parse_flight(self, item: Any) -> FlightSnapshot | None:
        if not isinstance(item, dict):
            return None
        live = item.get("live")
        if not isinstance(live, dict):
            return None

        latitude = _to_float(live.get("latitude"))
        longitude = _to_float(live.get("longitude"))
        if latitude is None or longitude is None:
            return None

        departure = item.get("departure") if isinstance(item.get("departure"), dict) else {}
        arrival = item.get("arrival") if isinstance(item.get("arrival"), dict) else {}
        airline = item.get("airline") if isinstance(item.get("airline"), dict) else {}
        flight = item.get("flight") if isinstance(item.get("flight"), dict) else {}

        callsign = str(flight.get("iata") or flight.get("icao") or "").strip()
        flight_number = str(flight.get("number") or "").strip()
        if not callsign and not flight_number:
            return None

        return FlightSnapshot(
            callsign=callsign or flight_number,
            airline=str(airline.get("name") or "").strip(),
            flight_number=flight_number,
            latitude=latitude,
            longitude=longitude,
            altitude_m=_to_float(live.get("altitude")) or 0.0,
            heading_degrees=_to_float(live.get("direction")) or 0.0,
            is_ground=bool(live.get("is_ground")),
            departure_code=str(departure.get("icao") or departure.get("iata") or "").strip(),
            destination_code=str(arrival.get("icao") or arrival.get("iata") or "").strip(),
            destination_name=str(arrival.get("airport") or "").strip(),
        )


def _to_float(value: Any) -> float | None:
    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
