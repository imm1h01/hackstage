from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

type LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class Settings(BaseSettings):
    """Service settings loaded from the process environment and local .env."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "VYBE Intelligence Core"
    app_version: str = "0.1.0"
    app_env: str = "development"
    app_debug: bool = False
    api_prefix: Annotated[str, Field(pattern=r"^(/[A-Za-z0-9_-]+)+$")] = "/api/v1/intelligence"
    host: str = "127.0.0.1"
    port: Annotated[int, Field(ge=1, le=65535)] = 8000
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:8501",
            "http://127.0.0.1:8501",
        ]
    )
    log_level: LogLevel = "INFO"
    dataset_dir: Path = Path("data/synthetic")
    forecast_artifact_dir: Path | None = None
    real_dataset_dir: Path | None = None
    real_identity_cache_path: Path = Path("private/real-identities.sqlite3")
    niche_catalog_path: Path = Path("data/niche/catalog.sqlite3")
    public_interest_dir: Path = Path("data/public_interest")
    wikidata_user_agent: str = "VYBE-Intelligence/0.1 (https://github.com/imm1h01/hackstage)"
    musicbrainz_user_agent: str = "VYBE-Intelligence/0.1 (https://github.com/imm1h01/hackstage)"
    telemetry_enabled: bool = False

    @field_validator("cors_origins")
    @classmethod
    def validate_origins(cls, origins: list[str]) -> list[str]:
        for origin in origins:
            url = urlsplit(origin)
            if (
                url.scheme not in {"http", "https"}
                or not url.hostname
                or url.username is not None
                or url.port == 0
                or "*" in origin
                or any(character.isspace() for character in origin)
                or origin != f"{url.scheme}://{url.netloc}"
            ):
                raise ValueError(f"Expected an explicit HTTP(S) origin: {origin!r}")
        return origins
