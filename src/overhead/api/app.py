"""FastAPI app: the JSON API under /api and the built frontend at /.

    uvicorn overhead.api.app:app --reload

Caching: successful responses carry ``s-maxage`` so a CDN can answer repeat requests.
Errors are never cached.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Literal

import httpx
from fastapi import FastAPI, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from overhead import __version__
from overhead.api.schemas import AreaResponse, ErrorDetail, ErrorResponse, VisibleResponse
from overhead.core.area import AREA_RADIUS_KM, MAX_RADIUS_KM, is_cell_center
from overhead.core.models import GeoPoint, SourceKind, ViewParams
from overhead.factory import Services, build_client, build_services
from overhead.providers.base import RateLimitedError
from overhead.service import NoLiveDataError, fetch_first, retry_after_from
from overhead.settings import Settings

log = logging.getLogger(__name__)

DEMO_MAX_AGE_S = 5
"""Demo responses are cached briefly, so live data returns quickly once upstream recovers."""
NO_STORE = "no-store"

ErrorCode = Literal["invalid_request", "rate_limited", "upstream_unavailable", "internal_error"]


def cache_control(max_age_s: int) -> str:
    """Browsers always revalidate; shared caches (the CDN) may keep it ``max_age_s``."""
    if max_age_s <= 0:
        return NO_STORE
    return f"public, max-age=0, s-maxage={max_age_s}, stale-while-revalidate={max_age_s}"


def error_response(
    status: int, code: ErrorCode, message: str, retry_after_s: int | None = None
) -> JSONResponse:
    body = ErrorResponse(error=ErrorDetail(code=code, message=message, retry_after_s=retry_after_s))
    headers = {"Cache-Control": NO_STORE}
    if retry_after_s is not None:
        headers["Retry-After"] = str(retry_after_s)
    return JSONResponse(body.model_dump(), status_code=status, headers=headers)


def no_live_data_response(retry_after_s: int | None, *, rate_limited: bool) -> JSONResponse:
    if rate_limited:
        wait = f" Try again in {_minutes(retry_after_s)}." if retry_after_s else ""
        return error_response(
            httpx.codes.SERVICE_UNAVAILABLE,
            "rate_limited",
            f"Live flight data has reached its request limit.{wait}",
            retry_after_s,
        )
    return error_response(
        httpx.codes.SERVICE_UNAVAILABLE,
        "upstream_unavailable",
        "Live flight data is not responding. Try again in a minute.",
    )


def _minutes(seconds: int | None) -> str:
    if seconds is None or seconds < 90:
        return "a minute"
    return f"about {round(seconds / 60)} minutes"


class _Runtime:
    """Builds the HTTP client and services on first use, so importing the app is cheap
    and works on hosts that skip ASGI lifespan events."""

    def __init__(self, settings: Settings, services: Services | None) -> None:
        self.settings = settings
        self._services = services
        self._client: httpx.AsyncClient | None = None

    @property
    def services(self) -> Services:
        if self._services is None:
            self._client = build_client(self.settings)
            self._services = build_services(self.settings, self._client)
        return self._services

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()


def configure_logging(level: str) -> None:
    """uvicorn and Vercel set up only their own loggers, so without this the app's INFO
    lines (one per upstream call among them) would be dropped. Adds a stderr handler
    only when nothing else will print them, so lines are never doubled."""
    logger = logging.getLogger("overhead")
    logger.setLevel(level.upper())
    if not logger.handlers and not logging.getLogger().handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
        logger.addHandler(handler)


def create_app(settings: Settings | None = None, services: Services | None = None) -> FastAPI:
    runtime = _Runtime(settings or Settings(), services)
    configure_logging(runtime.settings.log_level)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await runtime.close()

    app = FastAPI(
        title="Overhead",
        summary="What plane am I looking at, and where is it going?",
        version=__version__,
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, exc: RequestValidationError) -> JSONResponse:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in e['loc'][1:])}: {e['msg']}" for e in exc.errors()
        )
        return error_response(httpx.codes.UNPROCESSABLE_ENTITY, "invalid_request", problems)

    @app.exception_handler(Exception)
    async def internal_error(_: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error", exc_info=exc)
        return error_response(
            httpx.codes.INTERNAL_SERVER_ERROR, "internal_error", "Something went wrong on our side."
        )

    error_responses: dict[int | str, dict[str, object]] = {
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    }

    @app.get("/api/visible", response_model=VisibleResponse, responses=error_responses)
    async def visible(
        response: Response,
        *,
        lat: Annotated[float, Query(ge=-90, le=90)],
        lon: Annotated[float, Query(ge=-180, le=180)],
        bearing: Annotated[float, Query(ge=0, le=360, description="Degrees from north.")] = 0,
        fov: Annotated[float, Query(ge=10, le=360, description="View width in degrees.")] = 90,
        radius_km: Annotated[float, Query(ge=1, le=MAX_RADIUS_KM)] = 35,
    ) -> VisibleResponse | JSONResponse:
        """Aircraft in view from a point on the ground, nearest first."""
        view = ViewParams(GeoPoint(lat, lon), bearing % 360, fov, radius_km)
        try:
            report = await runtime.services.sky.look(view)
        except NoLiveDataError as exc:
            limited = any(isinstance(e, RateLimitedError) for e in exc.errors)
            return no_live_data_response(exc.retry_after_s, rate_limited=limited)
        live = report.freshness.kind is SourceKind.LIVE
        max_age = runtime.settings.cdn_max_age_s if live else DEMO_MAX_AGE_S
        response.headers["Cache-Control"] = cache_control(max_age)
        return VisibleResponse.of(report)

    @app.get("/api/area", response_model=AreaResponse, responses=error_responses)
    async def area(
        response: Response,
        lat: Annotated[float, Query(ge=-90, le=90, description="A 0.1-degree cell centre.")],
        lon: Annotated[float, Query(ge=-180, le=180, description="A 0.1-degree cell centre.")],
    ) -> AreaResponse | JSONResponse:
        """Raw aircraft around a grid cell: the shared upstream fetch behind /api/visible."""
        center = GeoPoint(lat, lon)
        if not is_cell_center(center):
            return error_response(
                httpx.codes.UNPROCESSABLE_ENTITY,
                "invalid_request",
                "lat and lon must be a 0.1-degree grid cell centre, like 42.4 and -71.1.",
            )
        snapshot, errors = await fetch_first(runtime.services.area_sources, center, AREA_RADIUS_KM)
        if snapshot is None:
            if any(isinstance(e, RateLimitedError) for e in errors):
                # 429 tells the caller (our own /api/visible) to move on, not to retry.
                return error_response(
                    httpx.codes.TOO_MANY_REQUESTS,
                    "rate_limited",
                    "Upstream request limit reached.",
                    retry_after_from(errors),
                )
            return error_response(
                httpx.codes.SERVICE_UNAVAILABLE, "upstream_unavailable", "No live source answered."
            )
        response.headers["Cache-Control"] = cache_control(runtime.settings.cdn_max_age_s)
        return AreaResponse.of(center.lat, center.lon, AREA_RADIUS_KM, snapshot)

    @app.get("/api/health", include_in_schema=False)
    async def health(response: Response) -> dict[str, str]:
        response.headers["Cache-Control"] = NO_STORE
        return {"status": "ok", "version": __version__}

    web_dir = runtime.settings.web_dir
    if web_dir.is_dir():
        app.frontend("/", directory=web_dir)
    else:
        log.info("no built frontend at %s; serving the API only", web_dir)
    return app


app = create_app()
