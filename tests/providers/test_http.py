import logging

import httpx
import pytest
import respx

from overhead.providers.base import RateLimitedError, UnavailableError
from overhead.providers.http import retry_after_seconds, send
from tests.conftest import FakeSleep

pytestmark = pytest.mark.anyio
URL = "https://example.test/data"


@respx.mock
async def test_returns_success_without_retry(
    client: httpx.AsyncClient, fake_sleep: FakeSleep
) -> None:
    route = respx.get(URL).respond(200, json={"ok": True})
    response = await send(client, "GET", URL, source="t", sleep=fake_sleep)
    assert response.json() == {"ok": True}
    assert route.call_count == 1
    assert fake_sleep.delays == []


@respx.mock
async def test_retries_connection_errors_then_succeeds(
    client: httpx.AsyncClient, fake_sleep: FakeSleep
) -> None:
    route = respx.get(URL).mock(
        side_effect=[httpx.ConnectTimeout("slow"), httpx.Response(200, json={})]
    )
    await send(client, "GET", URL, source="t", sleep=fake_sleep)
    assert route.call_count == 2
    assert len(fake_sleep.delays) == 1


@respx.mock
async def test_retries_gateway_errors_with_growing_backoff(
    client: httpx.AsyncClient, fake_sleep: FakeSleep
) -> None:
    route = respx.get(URL).mock(
        side_effect=[httpx.Response(503), httpx.Response(502), httpx.Response(200, json={})]
    )
    await send(client, "GET", URL, source="t", sleep=fake_sleep, backoff_s=0.3)
    assert route.call_count == 3
    first, second = fake_sleep.delays
    assert 0.24 <= first <= 0.36
    assert 0.72 <= second <= 1.08


@respx.mock
async def test_gives_up_after_limited_retries(
    client: httpx.AsyncClient, fake_sleep: FakeSleep
) -> None:
    route = respx.get(URL).respond(504)
    with pytest.raises(UnavailableError, match="HTTP 504"):
        await send(client, "GET", URL, source="t", sleep=fake_sleep, retries=2)
    assert route.call_count == 3


@respx.mock
async def test_blocked_connection_is_unavailable(
    client: httpx.AsyncClient, fake_sleep: FakeSleep
) -> None:
    respx.get(URL).mock(side_effect=httpx.ConnectTimeout("blocked"))
    with pytest.raises(UnavailableError, match=r"ConnectTimeout contacting example\.test") as info:
        await send(client, "GET", URL, source="feed", sleep=fake_sleep)
    assert info.value.source == "feed"


@respx.mock
async def test_rate_limit_is_not_retried(client: httpx.AsyncClient, fake_sleep: FakeSleep) -> None:
    route = respx.get(URL).respond(429, headers={"Retry-After": "120"})
    with pytest.raises(RateLimitedError) as info:
        await send(client, "GET", URL, source="t", sleep=fake_sleep)
    assert info.value.retry_after_s == 120
    assert route.call_count == 1
    assert fake_sleep.delays == []


@respx.mock
async def test_other_statuses_are_returned_to_caller(
    client: httpx.AsyncClient, fake_sleep: FakeSleep
) -> None:
    route = respx.get(URL).respond(404)
    response = await send(client, "GET", URL, source="t", sleep=fake_sleep)
    assert response.status_code == 404
    assert route.call_count == 1


@respx.mock
async def test_logs_every_attempt_without_the_path(
    client: httpx.AsyncClient, fake_sleep: FakeSleep, caplog: pytest.LogCaptureFixture
) -> None:
    url = "https://example.test/v2/point/42.3658/-71.0619/19"
    respx.get(url).mock(
        side_effect=[httpx.ConnectTimeout("slow"), httpx.Response(503), httpx.Response(200)]
    )
    with caplog.at_level(logging.INFO, logger="overhead.providers.http"):
        await send(client, "GET", url, source="feed", sleep=fake_sleep)
    calls = [r.getMessage() for r in caplog.records if r.getMessage().startswith("upstream call")]
    assert [c.split(" in ")[0] for c in calls] == [
        "upstream call source=feed GET example.test -> ConnectTimeout",
        "upstream call source=feed GET example.test -> 503",
        "upstream call source=feed GET example.test -> 200",
    ]
    assert all(c.endswith(" ms") for c in calls)
    assert "42.3658" not in caplog.text


@respx.mock
async def test_logs_rate_limited_call(
    client: httpx.AsyncClient, fake_sleep: FakeSleep, caplog: pytest.LogCaptureFixture
) -> None:
    respx.get(URL).respond(429)
    with (
        caplog.at_level(logging.INFO, logger="overhead.providers.http"),
        pytest.raises(RateLimitedError),
    ):
        await send(client, "GET", URL, source="feed", sleep=fake_sleep)
    assert "upstream call source=feed GET example.test -> 429" in caplog.text


@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        ({"retry-after": "30"}, 30),
        ({"x-rate-limit-retry-after-seconds": "3600"}, 3600),
        ({"retry-after": "Wed, 21 Oct 2026 07:28:00 GMT"}, None),
        ({}, None),
    ],
)
def test_retry_after_seconds(headers: dict[str, str], expected: int | None) -> None:
    assert retry_after_seconds(httpx.Headers(headers)) == expected
