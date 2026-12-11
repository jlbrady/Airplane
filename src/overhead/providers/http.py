"""Shared HTTP behaviour: timeouts, limited retries with backoff, typed errors."""

from __future__ import annotations

import asyncio
import logging
import random
import time
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

import httpx

from overhead.providers.base import RateLimitedError, UnavailableError

log = logging.getLogger(__name__)

DEFAULT_USER_AGENT = "overhead/0.2"
RETRY_STATUSES = frozenset({502, 503, 504})
RETRY_AFTER_HEADERS = ("retry-after", "x-rate-limit-retry-after-seconds")

Sleep = Callable[[float], Awaitable[None]]


def make_client(timeout_s: float = 8.0, user_agent: str = DEFAULT_USER_AGENT) -> httpx.AsyncClient:
    """One client per process: connection pooling across requests and sources."""
    return httpx.AsyncClient(
        timeout=httpx.Timeout(timeout_s, connect=min(5.0, timeout_s)),
        headers={"User-Agent": user_agent, "Accept": "application/json"},
        follow_redirects=False,
    )


def retry_after_seconds(headers: Mapping[str, str]) -> int | None:
    for name in RETRY_AFTER_HEADERS:
        value = headers.get(name)
        if value is not None and value.strip().isdigit():
            return int(value.strip())
    return None


async def send(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    source: str,
    retries: int = 2,
    backoff_s: float = 0.3,
    sleep: Sleep = asyncio.sleep,
    **kwargs: Any,
) -> httpx.Response:
    """Send a request, retrying connection errors and 502/503/504 a limited number of times.

    Raises RateLimitedError on 429 (never retried: the next source is a better bet than
    waiting) and UnavailableError when retries run out. Other responses, including 4xx and
    other 5xx, are returned for the caller to interpret.
    """
    attempt = 0
    host = httpx.URL(url).host
    while True:
        started = time.perf_counter()
        try:
            response = await client.request(method, url, **kwargs)
        except httpx.TransportError as exc:
            problem = f"{type(exc).__name__} contacting {host}"
            _log_call(source, method, host, type(exc).__name__, started)
        else:
            _log_call(source, method, host, str(response.status_code), started)
            if response.status_code == httpx.codes.TOO_MANY_REQUESTS:
                raise RateLimitedError(
                    source, "rate limited (HTTP 429)", retry_after_seconds(response.headers)
                )
            if response.status_code not in RETRY_STATUSES:
                return response
            problem = f"HTTP {response.status_code}"

        if attempt >= retries:
            raise UnavailableError(source, problem)
        delay = backoff_s * (3**attempt) * (0.8 + 0.4 * random.random())  # noqa: S311
        log.info("%s: %s, retrying in %.2fs", source, problem, delay)
        await sleep(delay)
        attempt += 1


def _log_call(source: str, method: str, host: str, outcome: str, started: float) -> None:
    """One line per upstream request, retries included, so logs can count usage per source.

    Only the host is logged: paths carry visitors' coordinates.
    """
    elapsed_ms = round((time.perf_counter() - started) * 1000)
    log.info(
        "upstream call source=%s %s %s -> %s in %d ms", source, method, host, outcome, elapsed_ms
    )
