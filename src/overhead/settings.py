"""Configuration from environment variables (prefix ``OVERHEAD_``) or a local ``.env`` file.

Every variable is documented in ``.env.example`` at the repository root. Secrets are
only ever read from the environment; nothing is loaded from paths inside the package.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Annotated, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from overhead.providers.http import DEFAULT_USER_AGENT


class PositionSourceName(StrEnum):
    ADSB_LOL = "adsblol"
    ADSB_FI = "adsbfi"
    OPENSKY = "opensky"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="OVERHEAD_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    position_sources: Annotated[list[PositionSourceName], NoDecode] = Field(
        default=[PositionSourceName.ADSB_LOL, PositionSourceName.ADSB_FI],
        min_length=1,
        description="Live position sources in the order to try them, comma-separated.",
    )
    demo_fallback: bool = Field(
        default=True, description="Serve labelled demo data when every live source fails."
    )
    adsblol_api_key: SecretStr | None = Field(
        default=None, description="Optional adsb.lol key (sent as x-api-key) for a higher quota."
    )
    opensky_client_id: str | None = None
    opensky_client_secret: SecretStr | None = None
    user_agent: str = Field(
        default=DEFAULT_USER_AGENT,
        description="User-Agent for upstream requests. Adding a contact URL is good manners.",
    )
    http_timeout_s: float = Field(default=8.0, gt=0, le=30)
    route_lookup_budget_s: float = Field(
        default=6.0, gt=0, le=25, description="Time allowed for all route lookups in a request."
    )
    max_concurrent_lookups: int = Field(default=6, ge=1, le=20)
    route_cache_ttl_s: float = Field(default=1800, ge=0)
    route_cache_miss_ttl_s: float = Field(default=600, ge=0)
    cdn_max_age_s: int = Field(
        default=15, ge=0, le=300, description="s-maxage on live API responses."
    )
    area_base_url: str | None = Field(
        default=None,
        description="Public URL of this app (e.g. https://planes.jamesbrady.dev). When set, "
        "/api/visible reads shared areas through the CDN-cached /api/area endpoint.",
    )
    web_dir: Path = Field(
        default=Path("web/dist"),
        description="Built frontend to serve at /. Skipped if the folder does not exist.",
    )
    log_level: str = "INFO"

    @field_validator("position_sources", mode="before")
    @classmethod
    def _split_sources(cls, value: object) -> object:
        if isinstance(value, str):
            return [part.strip().lower() for part in value.split(",") if part.strip()]
        return value

    @model_validator(mode="after")
    def _opensky_credentials_come_in_pairs(self) -> Self:
        if bool(self.opensky_client_id) != bool(self.opensky_client_secret):
            msg = (
                "Set both OVERHEAD_OPENSKY_CLIENT_ID and OVERHEAD_OPENSKY_CLIENT_SECRET, "
                "or neither."
            )
            raise ValueError(msg)
        return self
