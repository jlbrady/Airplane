import time

import pytest

from overhead.core.models import GeoPoint, SourceKind, ViewParams
from overhead.providers.base import BadResponseError, RateLimitedError, UnavailableError
from overhead.service import NoLiveDataError, SkyService, describe_failure
from tests.fakes import AIRLINES, AIRPORTS, BOSTON, FakePositions, FakeRoutes, plane

pytestmark = pytest.mark.anyio

VIEW = ViewParams(position=BOSTON, bearing_deg=20.0, fov_deg=90.0, radius_km=35.0)
LONDON = GeoPoint(51.47, -0.4543)


def service(
    positions: list[FakePositions],
    routes: list[FakeRoutes] | None = None,
    *,
    demo: FakePositions | None = None,
    demo_routes: list[FakeRoutes] | None = None,
    budget_s: float = 2.0,
    concurrency: int = 6,
) -> SkyService:
    return SkyService(
        positions=positions,
        routes=routes or [],
        airports=AIRPORTS,
        airlines=AIRLINES,
        demo_positions=demo,
        demo_routes=demo_routes or [],
        max_concurrent_lookups=concurrency,
        route_lookup_budget_s=budget_s,
    )


async def test_live_report_is_filtered_and_enriched() -> None:
    feed = FakePositions("adsb.lol", [plane("JBU470"), plane("ACA763", bearing=200.0)])
    routes = FakeRoutes("adsbdb", {"JBU470": ("KBOS", "KJFK")})
    report = await service([feed], [routes]).look(VIEW)

    assert report.freshness.kind is SourceKind.LIVE
    assert report.freshness.source == "adsb.lol"
    assert report.freshness.fallback_reason is None
    assert report.diagnostics.outside_view == 1
    [s] = report.sightings
    assert s.airline is not None
    assert s.airline.name == "JetBlue Airways"
    assert s.route is not None
    assert (s.route.origin.city, s.route.destination.city) == ("Boston", "New York")
    assert s.route.plausible is True
    assert routes.asked == ["JBU470"]  # the plane outside the view is not looked up


async def test_backup_feed_is_used_when_primary_fails() -> None:
    primary = FakePositions("adsb.lol", error=UnavailableError("adsb.lol", "ConnectTimeout"))
    backup = FakePositions("adsb.fi", [plane("JBU470")])
    report = await service([primary, backup]).look(VIEW)
    assert report.freshness.source == "adsb.fi"
    assert report.freshness.kind is SourceKind.LIVE
    assert report.freshness.fallback_reason is None
    assert len(report.sightings) == 1


async def test_demo_fallback_when_every_feed_fails() -> None:
    feeds = [
        FakePositions("adsb.lol", error=RateLimitedError("adsb.lol", "429", retry_after_s=120)),
        FakePositions("adsb.fi", error=UnavailableError("adsb.fi", "HTTP 503")),
    ]
    demo = FakePositions("Demo data", [plane("ACA763")], kind=SourceKind.DEMO)
    live_routes = FakeRoutes("adsbdb", {"ACA763": ("KBOS", "CYYZ")})
    demo_routes = FakeRoutes("Demo data", {"ACA763": ("KBOS", "CYYZ")})
    report = await service(feeds, [live_routes], demo=demo, demo_routes=[demo_routes]).look(VIEW)

    assert report.freshness.kind is SourceKind.DEMO
    assert report.freshness.retry_after_s == 120
    assert report.freshness.fallback_reason == (
        "The live feed has reached its request limit. Showing a recorded example instead."
    )
    assert report.view == VIEW
    assert live_routes.asked == []  # demo flights never hit live route sources
    assert report.sightings[0].route is not None


async def test_demo_far_from_visitor_moves_view_to_boston() -> None:
    feeds = [FakePositions("adsb.lol", error=UnavailableError("adsb.lol", "blocked"))]
    demo = FakePositions("Demo data", [plane("ACA763")], kind=SourceKind.DEMO)
    view = ViewParams(position=LONDON, bearing_deg=90.0, fov_deg=90.0, radius_km=35.0)
    report = await service(feeds, demo=demo).look(view)
    assert report.view.position == BOSTON
    assert report.view.bearing_deg == 90.0
    assert report.freshness.fallback_reason is not None
    assert "over Boston" in report.freshness.fallback_reason


async def test_no_demo_raises_with_retry_after() -> None:
    feeds = [FakePositions("adsb.lol", error=RateLimitedError("adsb.lol", "429", 300))]
    with pytest.raises(NoLiveDataError) as info:
        await service(feeds).look(VIEW)
    assert info.value.retry_after_s == 300
    assert "adsb.lol" in str(info.value)


async def test_route_sources_follow_merge_rule() -> None:
    feed = FakePositions("adsb.lol", [plane("JBU470"), plane("ACA763", bearing=30.0)])
    first = FakeRoutes("first", {"ACA763": ("CYYZ", "KBOS")})
    second = FakeRoutes("second", {"JBU470": ("KBOS", "KJFK"), "ACA763": ("KBOS", "KJFK")})
    report = await service([feed], [first, second]).look(VIEW)
    by_callsign = {s.aircraft.callsign: s.route for s in report.sightings}
    assert by_callsign["ACA763"] is not None
    assert by_callsign["ACA763"].source == "first"  # first complete answer wins
    assert by_callsign["JBU470"] is not None
    assert by_callsign["JBU470"].source == "second"  # unknown to first: asked second
    assert second.asked == ["JBU470"]


async def test_failing_route_source_falls_through() -> None:
    feed = FakePositions("adsb.lol", [plane("JBU470")])
    broken = FakeRoutes("broken", error=UnavailableError("broken", "HTTP 500"))
    working = FakeRoutes("working", {"JBU470": ("KBOS", "KJFK")})
    report = await service([feed], [broken, working]).look(VIEW)
    assert report.sightings[0].route is not None


async def test_rate_limited_route_source_is_skipped_for_rest_of_request() -> None:
    feed = FakePositions("adsb.lol", [plane(f"JBU{n}", hex_code=f"a{n}") for n in range(1, 5)])
    limited = FakeRoutes("adsbdb", error=RateLimitedError("adsbdb", "429"))
    report = await service([feed], [limited], concurrency=1).look(VIEW)
    assert len(limited.asked) == 1
    assert all(s.route is None for s in report.sightings)


async def test_route_lookups_respect_time_budget() -> None:
    feed = FakePositions("adsb.lol", [plane("JBU470")])
    slow = FakeRoutes("slow", {"JBU470": ("KBOS", "KJFK")}, delay_s=5.0)
    started = time.monotonic()
    report = await service([feed], [slow], budget_s=0.05).look(VIEW)
    assert time.monotonic() - started < 1.0
    assert report.sightings[0].route is None


async def test_lookups_are_deduplicated_limited_and_skip_private_callsigns() -> None:
    planes = [plane("JBU470", hex_code="a1"), plane("JBU470", hex_code="a2", bearing=25.0)]
    planes += [plane(f"ACA{n}", hex_code=f"b{n}", bearing=15.0) for n in range(10)]
    planes += [plane("N824AH", hex_code="c1", bearing=30.0), plane(None, hex_code="c2")]
    routes = FakeRoutes("adsbdb", delay_s=0.01)
    await service([FakePositions("adsb.lol", planes)], [routes], concurrency=3).look(VIEW)
    assert sorted(routes.asked) == sorted(["JBU470", *(f"ACA{n}" for n in range(10))])
    assert routes.max_active <= 3


async def test_implausible_route_is_kept_but_flagged() -> None:
    # A Toronto -> New York route for a plane just north of Boston.
    feed = FakePositions("adsb.lol", [plane("ACA763")])
    routes = FakeRoutes("adsbdb", {"ACA763": ("CYYZ", "KJFK")})
    report = await service([feed], [routes]).look(VIEW)
    route = report.sightings[0].route
    assert route is not None
    assert route.plausible is False


@pytest.mark.parametrize(
    ("error", "text"),
    [
        (RateLimitedError("x", "429"), "The live feed has reached its request limit."),
        (UnavailableError("x", "timeout"), "The live feed is not responding."),
        (BadResponseError("x", "junk"), "The live feed sent data we could not read."),
    ],
)
def test_describe_failure(error: UnavailableError, text: str) -> None:
    assert describe_failure(error) == text
