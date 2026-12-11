"""Command-line interface: a thin layer over SkyService.

overhead                              # Boston demo location, looking NNE
overhead --lat 51.47 --lon -0.45 --bearing 270 --fov 120 --units metric
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from collections.abc import Callable, Sequence
from datetime import datetime

from pydantic import ValidationError

from overhead.core.explain import explain_empty
from overhead.core.models import GeoPoint, SkyReport, SourceKind, ViewParams
from overhead.core.sky import compass_point
from overhead.factory import build_client, build_services
from overhead.format import Units, altitude, distance, flight_name, route_text, where_in_sky
from overhead.service import NoLiveDataError
from overhead.settings import Settings

DEFAULT_VIEW = ViewParams(
    position=GeoPoint(42.365833, -71.061944),  # 50 Causeway St, Boston
    bearing_deg=20.0,
    fov_deg=90.0,
    radius_km=35.0,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="overhead",
        description="What plane am I looking at, and where is it going?",
    )
    d = DEFAULT_VIEW
    parser.add_argument("--lat", type=_bounded(-90, 90), default=d.position.lat)
    parser.add_argument("--lon", type=_bounded(-180, 180), default=d.position.lon)
    parser.add_argument(
        "--bearing", type=_bounded(0, 360), default=d.bearing_deg, help="degrees from north"
    )
    parser.add_argument(
        "--fov", type=_bounded(1, 360), default=d.fov_deg, help="width of view in degrees"
    )
    parser.add_argument("--radius-km", type=_bounded(1, 100), default=d.radius_km)
    parser.add_argument("--units", type=Units, choices=list(Units), default=Units.IMPERIAL)
    parser.add_argument("-v", "--verbose", action="store_true", help="show upstream logging")
    return parser


def _bounded(low: float, high: float) -> Callable[[str], float]:
    def parse(text: str) -> float:
        value = float(text)
        if not low <= value <= high:
            msg = f"must be between {low:g} and {high:g}"
            raise argparse.ArgumentTypeError(msg)
        return value

    return parse


def render(report: SkyReport, units: Units, now: datetime) -> str:
    v, f = report.view, report.freshness
    lines = [
        f"Looking {compass_point(v.bearing_deg)} ({v.bearing_deg:g}°), {v.fov_deg:g}° wide, "
        f"within {distance(v.radius_km, units)} of {v.position.lat:.4f}, {v.position.lon:.4f}",
    ]
    if f.kind is SourceKind.DEMO:
        lines.append(f"Demo data, recorded {f.data_time:%d %b %Y %H:%M} UTC. {f.fallback_reason}")
    else:
        age = max(0, round((now - f.data_time).total_seconds()))
        lines.append(f"Live data from {f.source}, {age} s old.")
    lines.append("")

    if not report.sightings:
        lines.append(explain_empty(report.diagnostics))
        return "\n".join(lines)

    for number, s in enumerate(report.sightings, start=1):
        lines.append(f"{number:>2}  {flight_name(s)}   {route_text(s.route)}")
        lines.append(
            f"    {where_in_sky(s.bearing_deg, s.elevation_deg)} · "
            f"{altitude(s.aircraft.altitude_m, units)} · {distance(s.distance_km, units)} away"
        )
    return "\n".join(lines)


async def run(view: ViewParams, units: Units, settings: Settings) -> int:
    async with build_client(settings) as client:
        service = build_services(settings, client).sky
        try:
            report = await service.look(view)
        except NoLiveDataError as exc:
            wait = f" Try again in {exc.retry_after_s} s." if exc.retry_after_s else ""
            print(f"No live data right now.{wait}", file=sys.stderr)
            logging.getLogger(__name__).info("all sources failed: %s", exc)
            return 1
    print(render(report, units, service.clock()))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        settings = Settings()
    except ValidationError as exc:
        print(f"Configuration error:\n{exc}", file=sys.stderr)
        return 2
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else settings.log_level.upper(),
        format="%(levelname)s %(name)s: %(message)s",
    )
    if not args.verbose:
        logging.getLogger("httpx").setLevel(logging.WARNING)
    view = ViewParams(
        position=GeoPoint(args.lat, args.lon),
        bearing_deg=args.bearing % 360,
        fov_deg=args.fov,
        radius_km=args.radius_km,
    )
    return asyncio.run(run(view, args.units, settings))
