"""Regenerate the bundled airport and airline tables in src/overhead/data/.

Sources (both free to redistribute):
- OurAirports airports.csv, public domain: https://ourairports.com/data/
- Virtual Radar Server standing data, airlines, CC0 1.0:
  https://github.com/vradarserver/standing-data

Run with: uv run python scripts/build_reference_data.py
"""

from __future__ import annotations

import csv
import io
import sys
from pathlib import Path

import httpx

OURAIRPORTS_URL = "https://davidmegginson.github.io/ourairports-data/airports.csv"
VRS_AIRLINES_URL = (
    "https://raw.githubusercontent.com/vradarserver/standing-data/main/"
    "airlines/schema-01/airlines.csv"
)
DATA_DIR = Path(__file__).resolve().parents[1] / "src" / "overhead" / "data"
KEEP_AIRPORT_TYPES = {"large_airport", "medium_airport"}


def fetch(client: httpx.Client, url: str) -> str:
    response = client.get(url, follow_redirects=True)
    response.raise_for_status()
    return response.content.decode("utf-8-sig")


def build_airports(raw: str) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for row in csv.DictReader(io.StringIO(raw)):
        scheduled = row["scheduled_service"] == "yes"
        if row["type"] not in KEEP_AIRPORT_TYPES and not scheduled:
            continue
        gps = row["gps_code"].strip().upper()
        icao = row["icao_code"].strip().upper() or (gps if len(gps) == 4 and gps.isalpha() else "")
        iata = row["iata_code"].strip().upper()
        if not icao and not iata:
            continue
        rows.append(
            {
                "icao": icao,
                "iata": iata,
                "name": row["name"].strip(),
                "city": row["municipality"].strip(),
                "country": row["iso_country"].strip(),
                "lat": f"{float(row['latitude_deg']):.4f}",
                "lon": f"{float(row['longitude_deg']):.4f}",
            }
        )
    rows.sort(key=lambda r: (r["icao"] or "~", r["iata"]))
    return rows


def build_airlines(raw: str) -> list[dict[str, str]]:
    rows: dict[str, dict[str, str]] = {}
    for row in csv.DictReader(io.StringIO(raw)):
        icao = row["ICAO"].strip().upper()
        if len(icao) != 3 or not icao.isalpha():
            continue
        rows[icao] = {
            "icao": icao,
            "iata": row["IATA"].strip().upper(),
            "name": row["Name"].strip(),
        }
    return [rows[k] for k in sorted(rows)]


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    with httpx.Client(timeout=60.0, headers={"User-Agent": "overhead-build-data/1"}) as client:
        airports = build_airports(fetch(client, OURAIRPORTS_URL))
        airlines = build_airlines(fetch(client, VRS_AIRLINES_URL))
    write_csv(DATA_DIR / "airports.csv", airports)
    write_csv(DATA_DIR / "airlines.csv", airlines)
    print(f"wrote {len(airports)} airports and {len(airlines)} airlines to {DATA_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
