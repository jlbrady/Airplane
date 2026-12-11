import pytest
from pydantic import ValidationError

from overhead.settings import PositionSourceName, Settings


def settings(monkeypatch: pytest.MonkeyPatch, **env: str) -> Settings:
    for key, value in env.items():
        monkeypatch.setenv(f"OVERHEAD_{key.upper()}", value)
    return Settings(_env_file=None)  # type: ignore[call-arg]


def test_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    s = settings(monkeypatch)
    assert s.position_sources == [PositionSourceName.ADSB_LOL, PositionSourceName.ADSB_FI]
    assert s.demo_fallback is True
    assert s.adsblol_api_key is None
    assert s.cdn_max_age_s == 15


def test_sources_from_comma_list(monkeypatch: pytest.MonkeyPatch) -> None:
    s = settings(monkeypatch, position_sources=" OpenSky , adsbfi ")
    assert s.position_sources == [PositionSourceName.OPENSKY, PositionSourceName.ADSB_FI]


def test_unknown_source_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError):
        settings(monkeypatch, position_sources="adsblol,flightradar")


def test_empty_sources_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError):
        settings(monkeypatch, position_sources=" , ")


def test_opensky_credentials_must_come_in_pairs(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError, match="or neither"):
        settings(monkeypatch, opensky_client_id="me")
    s = settings(monkeypatch, opensky_client_id="me", opensky_client_secret="shh")  # noqa: S106
    assert s.opensky_client_secret is not None
    assert "shh" not in repr(s)  # secrets never appear in logs or tracebacks
