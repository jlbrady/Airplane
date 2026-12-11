import re

import pytest
import respx

from overhead.cli import DEFAULT_VIEW, build_parser, main
from tests.providers.test_readsb import AIRBORNE, payload

ADSB_LOL = re.compile(r"https://api\.adsb\.lol/v2/point/.*")
ADSB_FI = re.compile(r"https://opendata\.adsb\.fi/api/v3/.*")
ADSBDB = re.compile(r"https://api\.adsbdb\.com/v0/callsign/.*")


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch, tmp_path: object) -> None:
    monkeypatch.chdir(tmp_path)  # type: ignore[arg-type]  # no stray .env file
    for name in ("POSITION_SOURCES", "DEMO_FALLBACK", "ADSBLOL_API_KEY"):
        monkeypatch.delenv(f"OVERHEAD_{name}", raising=False)


def overhead_plane() -> dict[str, object]:
    # 10 km north-north-east of the default observer, at about 3,000 m.
    return {**AIRBORNE, "lat": 42.4503, "lon": -71.0193, "alt_geom": 9840, "seen_pos": 1.0}


@respx.mock
def test_live_run_prints_flights(capsys: pytest.CaptureFixture[str]) -> None:
    respx.get(ADSB_LOL).respond(200, json=payload(overhead_plane()))
    respx.get(ADSBDB).respond(404, json={"response": "unknown callsign"})
    assert main([]) == 0
    out = capsys.readouterr().out
    assert "Looking N (20°), 90° wide, within 22 mi of 42.3658, -71.0619" in out
    assert "Live data from adsb.lol" in out
    assert "JetBlue Airways · JBU470   Route unknown" in out
    assert "NNE" not in out
    assert "N, 17° above horizon · 9,800 ft · 6.2 mi away" in out


@respx.mock
def test_demo_fallback_is_labelled(capsys: pytest.CaptureFixture[str]) -> None:
    respx.get(ADSB_LOL).respond(503)
    respx.get(ADSB_FI).respond(429, headers={"Retry-After": "60"})
    assert main(["--units", "metric"]) == 0
    out = capsys.readouterr().out
    assert "Demo data, recorded" in out
    assert "Showing a recorded example instead." in out


@respx.mock
def test_no_live_data_without_demo(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OVERHEAD_DEMO_FALLBACK", "false")
    monkeypatch.setenv("OVERHEAD_POSITION_SOURCES", "adsbfi")
    respx.get(ADSB_FI).respond(429, headers={"Retry-After": "60"})
    assert main([]) == 1
    assert "No live data right now. Try again in 60 s." in capsys.readouterr().err


def test_bad_configuration_exits_2(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OVERHEAD_POSITION_SOURCES", "nope")
    assert main([]) == 2
    assert "Configuration error" in capsys.readouterr().err


@pytest.mark.parametrize("args", [["--lat", "91"], ["--fov", "0"], ["--radius-km", "500"]])
def test_out_of_range_arguments_are_rejected(args: list[str]) -> None:
    with pytest.raises(SystemExit) as info:
        build_parser().parse_args(args)
    assert info.value.code == 2


def test_defaults_match_boston_view() -> None:
    args = build_parser().parse_args([])
    assert (args.lat, args.lon, args.bearing) == (
        DEFAULT_VIEW.position.lat,
        DEFAULT_VIEW.position.lon,
        DEFAULT_VIEW.bearing_deg,
    )
