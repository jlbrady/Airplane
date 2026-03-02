import json
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from flight_tracker.geo import bounding_box_for_radius_km
from flight_tracker.models import FlightSnapshot
from flight_tracker.settings import ApiSettings, ObserverLocation


class FlightApiError(RuntimeError):
    pass


class RateLimitStatus:
    def __init__(
        self,
        total_allowed: int | None = None,
        remaining: int | None = None,
        resets_at: datetime | None = None,
        reset_note: str = "",
    ) -> None:
        self.total_allowed = total_allowed
        self.remaining = remaining
        self.resets_at = resets_at
        self.reset_note = reset_note


class OpenSkyClient:
    def __init__(self, settings: ApiSettings) -> None:
        self._settings = settings
        self._access_token = ""
        self._access_token_expires_at = 0.0
        self._client_id, self._client_secret = self._load_credentials()
        self._rate_limit_status = RateLimitStatus(
            total_allowed=None,
            reset_note="OpenSky does not expose a reset time before the limit is reached.",
        )

    @property
    def rate_limit_status(self) -> RateLimitStatus:
        return self._rate_limit_status

    def fetch_nearby_flights(
        self,
        observer: ObserverLocation,
        radius_km: float,
    ) -> list[FlightSnapshot]:
        lamin, lomin, lamax, lomax = bounding_box_for_radius_km(
            observer.latitude,
            observer.longitude,
            radius_km,
        )

        states_payload = self._get_json(
            "/states/all",
            {
                "lamin": f"{lamin:.6f}",
                "lomin": f"{lomin:.6f}",
                "lamax": f"{lamax:.6f}",
                "lomax": f"{lomax:.6f}",
            },
        )
        state_rows = states_payload.get("states")
        if state_rows is None:
            return []
        if not isinstance(state_rows, list):
            raise FlightApiError("Unexpected response shape from OpenSky states endpoint.")

        route_by_icao24, route_by_callsign = self._load_recent_routes()

        snapshots: list[FlightSnapshot] = []
        for row in state_rows:
            snapshot = self._parse_state(row, route_by_icao24, route_by_callsign)
            if snapshot is not None:
                snapshots.append(snapshot)
        return snapshots

    def enrich_routes_for_flights(self, flights: list[FlightSnapshot]) -> list[FlightSnapshot]:
        route_cache: dict[str, tuple[str, str]] = {}
        enriched: list[FlightSnapshot] = []

        for flight in flights:
            if flight.departure_code or flight.destination_code or not flight.icao24:
                enriched.append(flight)
                continue

            route = route_cache.get(flight.icao24)
            if route is None:
                route = self._load_recent_route_for_aircraft(flight.icao24)
                if route is not None:
                    route_cache[flight.icao24] = route

            if route is None:
                enriched.append(flight)
                continue

            enriched.append(
                replace(
                    flight,
                    departure_code=route[0],
                    destination_code=route[1],
                )
            )

        return enriched

    def _load_recent_routes(self) -> tuple[dict[str, tuple[str, str]], dict[str, tuple[str, str]]]:
        now = int(time.time())
        recent_flights = self._get_json(
            "/flights/all",
            {
                "begin": str(now - self._settings.history_window_seconds),
                "end": str(now),
            },
            allow_404=True,
        )

        if not isinstance(recent_flights, list):
            raise FlightApiError("Unexpected response shape from OpenSky flights endpoint.")

        by_icao24: dict[str, tuple[int, tuple[str, str]]] = {}
        by_callsign: dict[str, tuple[int, tuple[str, str]]] = {}

        for item in recent_flights:
            if not isinstance(item, dict):
                continue

            departure = str(item.get("estDepartureAirport") or "").strip()
            arrival = str(item.get("estArrivalAirport") or "").strip()
            if not departure and not arrival:
                continue

            last_seen = int(item.get("lastSeen") or 0)
            route = (departure, arrival)

            icao24 = str(item.get("icao24") or "").strip().lower()
            if icao24:
                current = by_icao24.get(icao24)
                if current is None or last_seen >= current[0]:
                    by_icao24[icao24] = (last_seen, route)

            callsign = str(item.get("callsign") or "").strip()
            if callsign:
                current = by_callsign.get(callsign)
                if current is None or last_seen >= current[0]:
                    by_callsign[callsign] = (last_seen, route)

        return (
            {key: value[1] for key, value in by_icao24.items()},
            {key: value[1] for key, value in by_callsign.items()},
        )

    def _load_recent_route_for_aircraft(self, icao24: str) -> tuple[str, str] | None:
        now = int(time.time())
        flights = self._get_json(
            "/flights/aircraft",
            {
                "icao24": icao24,
                "begin": str(now - self._settings.history_window_seconds),
                "end": str(now),
            },
            allow_404=True,
        )
        if not isinstance(flights, list):
            raise FlightApiError("Unexpected response shape from OpenSky aircraft endpoint.")

        best_last_seen = -1
        best_route: tuple[str, str] | None = None
        for item in flights:
            if not isinstance(item, dict):
                continue
            departure = str(item.get("estDepartureAirport") or "").strip()
            arrival = str(item.get("estArrivalAirport") or "").strip()
            if not departure and not arrival:
                continue
            last_seen = int(item.get("lastSeen") or 0)
            if last_seen >= best_last_seen:
                best_last_seen = last_seen
                best_route = (departure, arrival)
        return best_route

    def _parse_state(
        self,
        row: object,
        route_by_icao24: dict[str, tuple[str, str]],
        route_by_callsign: dict[str, tuple[str, str]],
    ) -> FlightSnapshot | None:
        if not isinstance(row, list) or len(row) < 17:
            return None

        icao24 = str(row[0] or "").strip().lower()
        callsign = str(row[1] or "").strip()
        longitude = _to_float(row[5])
        latitude = _to_float(row[6])
        if latitude is None or longitude is None:
            return None

        baro_altitude = _to_float(row[7])
        on_ground = bool(row[8])
        true_track = _to_float(row[10]) or 0.0
        geo_altitude = _to_float(row[13])

        departure_code = ""
        destination_code = ""
        route = route_by_icao24.get(icao24)
        if route is None and callsign:
            route = route_by_callsign.get(callsign)
        if route is not None:
            departure_code, destination_code = route

        return FlightSnapshot(
            callsign=callsign or icao24,
            airline="",
            flight_number=callsign or icao24,
            latitude=latitude,
            longitude=longitude,
            altitude_m=geo_altitude or baro_altitude or 0.0,
            heading_degrees=true_track,
            is_ground=on_ground,
            departure_code=departure_code,
            destination_code=destination_code,
            destination_name="",
            status="on_ground" if on_ground else "airborne",
            icao24=icao24,
        )

    def _get_json(
        self,
        path: str,
        params: dict[str, str],
        allow_404: bool = False,
    ) -> object:
        url = f"{self._settings.base_url}{path}?{urlencode(params)}"
        try:
            request = Request(url, headers=self._auth_headers())
            with urlopen(request, timeout=self._settings.timeout_seconds) as response:
                self._update_rate_limit_status(response.headers)
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            self._update_rate_limit_status(exc.headers)
            if allow_404 and exc.code == 404:
                return []
            raise FlightApiError(f"OpenSky request failed ({exc.code}) for {path}.") from exc
        except Exception as exc:
            raise FlightApiError(f"OpenSky request failed for {path}: {exc}") from exc

    def _auth_headers(self) -> dict[str, str]:
        token = self._get_access_token()
        if not token:
            return {}
        return {"Authorization": f"Bearer {token}"}

    def _get_access_token(self) -> str:
        if not self._client_id or not self._client_secret:
            return ""

        if self._access_token and time.time() < self._access_token_expires_at:
            return self._access_token

        token_url = (
            "https://auth.opensky-network.org/auth/realms/opensky-network/"
            "protocol/openid-connect/token"
        )
        body = urlencode(
            {
                "grant_type": "client_credentials",
                "client_id": self._client_id,
                "client_secret": self._client_secret,
            }
        ).encode("ascii")
        request = Request(
            token_url,
            data=body,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        try:
            with urlopen(request, timeout=self._settings.timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            raise FlightApiError(f"OpenSky auth failed: {exc}") from exc

        access_token = str(payload.get("access_token") or "").strip()
        expires_in = int(payload.get("expires_in") or 0)
        if not access_token:
            raise FlightApiError("OpenSky auth failed: missing access token.")

        self._access_token = access_token
        # Renew slightly before expiry.
        self._access_token_expires_at = time.time() + max(expires_in - 30, 30)
        return self._access_token

    def _load_credentials(self) -> tuple[str, str]:
        credentials_path = Path(__file__).resolve().parents[2] / "opensky_credentials.local.json"
        if not credentials_path.exists():
            return "", ""

        try:
            payload = json.loads(credentials_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise FlightApiError(f"Failed to read OpenSky credentials: {exc}") from exc

        client_id = str(payload.get("clientId") or "").strip()
        client_secret = str(payload.get("clientSecret") or "").strip()
        return client_id, client_secret

    def _update_rate_limit_status(self, headers: object) -> None:
        if headers is None:
            return

        total_allowed = _header_int(headers, "X-Rate-Limit-Limit")
        remaining = _header_int(headers, "X-Rate-Limit-Remaining")
        retry_after_seconds = (
            _header_int(headers, "X-Rate-Limit-Retry-After-Seconds")
            or _header_int(headers, "Retry-After")
        )
        response_date = _header_datetime(headers, "Date")

        resets_at = None
        reset_note = "OpenSky does not expose a reset time before the limit is reached."
        if retry_after_seconds is not None:
            base_time = response_date or datetime.now(timezone.utc)
            resets_at = base_time + timedelta(seconds=retry_after_seconds)
            reset_note = ""

        self._rate_limit_status = RateLimitStatus(
            total_allowed=total_allowed,
            remaining=remaining,
            resets_at=resets_at,
            reset_note=reset_note,
        )


def _to_float(value: object) -> float | None:
    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _header_int(headers: object, name: str) -> int | None:
    try:
        value = headers.get(name)
    except AttributeError:
        return None
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _header_datetime(headers: object, name: str) -> datetime | None:
    try:
        value = headers.get(name)
    except AttributeError:
        return None
    if not value:
        return None
    try:
        return parsedate_to_datetime(value).astimezone(timezone.utc)
    except (TypeError, ValueError, IndexError, OverflowError):
        return None
