"""Record the demo snapshot in src/overhead/data/demo/.

Positions come from adsb.lol (ODbL 1.0). Routes come from the Virtual Radar Server
standing data (CC0 1.0), never from adsbdb, whose route data may not be republished.

Daytime recordings make a busier demo. Run with: uv run python scripts/record_demo.py
"""

from __future__ import annotations

import csv
import io
import itertools
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import httpx

from overhead.core.models import Airport, GeoPoint, Route
from overhead.core.routes import airline_designator, check_plausibility
from overhead.data import load_airports

CENTER = (42.365833, -71.061944)  # 50 Causeway St, Boston
RADIUS_NM = 40
POSITIONS_URL = "https://api.adsb.lol/v2/point/{lat}/{lon}/{radius}"
ROUTES_BASE = "https://raw.githubusercontent.com/vradarserver/standing-data/main/routes/schema-01"
DEMO_DIR = Path(__file__).resolve().parents[1] / "src" / "overhead" / "data" / "demo"
KEEP_FIELDS = (
    "hex",
    "flight",
    "r",
    "t",
    "lat",
    "lon",
    "alt_baro",
    "alt_geom",
    "gs",
    "track",
    "true_heading",
    "seen_pos",
    "seen",
)


def normalise_callsign(callsign: str) -> str:
    """Strip leading zeros from the number, as the standing-data README describes."""
    code, number = callsign[:3], callsign[3:].lstrip("0")
    if not number or number.isalpha():
        number = "0" + number
    return code + number


def route_rows(client: httpx.Client, code: str, number: str) -> dict[str, str]:
    """callsign -> hyphenated airport codes, for one airline's file."""
    for name in (f"{code}-all.csv", f"{code}-{number[0]}.csv"):
        response = client.get(f"{ROUTES_BASE}/{code[0]}/{name}")
        if response.status_code == httpx.codes.OK:
            reader = csv.DictReader(io.StringIO(response.content.decode("utf-8-sig")))
            return {row["Callsign"]: row["AirportCodes"] for row in reader}
    return {}


def main() -> int:
    airports = load_airports()
    with httpx.Client(timeout=30.0, headers={"User-Agent": "overhead-record-demo/1"}) as client:
        url = POSITIONS_URL.format(lat=CENTER[0], lon=CENTER[1], radius=RADIUS_NM)
        response = client.get(url)
        response.raise_for_status()
        payload = response.json()
        aircraft = [
            {k: a[k] for k in KEEP_FIELDS if k in a}
            for a in payload["ac"]
            if a.get("lat") is not None
        ]

        routes: dict[str, dict[str, str]] = {}
        cache: dict[str, dict[str, str]] = {}
        for a in aircraft:
            callsign = (a.get("flight") or "").strip()
            code = airline_designator(callsign)
            if code is None:
                continue
            normalised = normalise_callsign(callsign)
            if code not in cache:
                cache[code] = route_rows(client, code, normalised[3:])
            codes = cache[code].get(normalised, "").split("-")
            leg = best_leg(codes, airports, (float(a["lat"]), float(a["lon"])))
            if leg:
                routes[callsign] = {"origin": leg[0], "destination": leg[1]}

    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    recorded = datetime.fromtimestamp(payload["now"] / 1000, tz=UTC)
    snapshot = {
        "source": "adsb.lol",
        "license": "ODbL-1.0",
        "recorded_at": recorded.isoformat(),
        "center": {"lat": CENTER[0], "lon": CENTER[1]},
        "now": payload["now"],
        "ac": aircraft,
    }
    (DEMO_DIR / "positions.json").write_text(json.dumps(snapshot, indent=1) + "\n")
    (DEMO_DIR / "routes.json").write_text(
        json.dumps(
            {"source": "VRS standing data", "license": "CC0-1.0", "routes": routes},
            indent=1,
            sort_keys=True,
        )
        + "\n"
    )
    print(f"recorded {len(aircraft)} aircraft and {len(routes)} routes at {recorded:%H:%M} UTC")
    return 0


def best_leg(
    codes: list[str], airports: dict[str, Airport], position: tuple[float, float]
) -> tuple[str, str] | None:
    """The leg of a multi-stop route that the aircraft's position fits, if any."""
    here = GeoPoint(*position)
    for origin_code, destination_code in itertools.pairwise(codes):
        origin, destination = airports.get(origin_code), airports.get(destination_code)
        if origin is None or destination is None:
            continue
        leg = check_plausibility(Route(origin, destination, "vrs"), here)
        if leg.plausible:
            return origin_code, destination_code
    return None


if __name__ == "__main__":
    sys.exit(main())
