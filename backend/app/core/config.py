"""Typed application configuration loaded from environment and .env files."""

from __future__ import annotations

from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"


class Settings(BaseSettings):
    """Runtime settings for the FastAPI control plane and Pi-hole v6 connector."""

    model_config = SettingsConfigDict(
        env_file=(str(PROJECT_ROOT / ".env"), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Pi-hole Network Command & Parental Control"
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    pihole_base_url: str = Field(
        default="http://pi.hole",
        alias="PIHOLE_BASE_URL",
    )
    pihole_password: str = Field(
        default="",
        alias="PIHOLE_PASSWORD",
    )
    pihole_demo_mode: bool = Field(
        default=False,
        alias="PIHOLE_DEMO_MODE",
    )
    pihole_timeout_seconds: float = Field(
        default=8.0,
        alias="PIHOLE_TIMEOUT_SECONDS",
    )
    pihole_verify_tls: bool = Field(
        default=False,
        alias="PIHOLE_VERIFY_TLS",
    )

    dashboard_admin_password: str = Field(
        default="",
        alias="DASHBOARD_ADMIN_PASSWORD",
    )
    session_secret_key: str = Field(
        default="",
        alias="SESSION_SECRET_KEY",
    )
    session_ttl_seconds: int = Field(
        default=86400,
        alias="SESSION_TTL_SECONDS",
    )

    sqlite_path: Path = Field(
        default=DEFAULT_DATA_DIR / "ncc.db",
        alias="SQLITE_PATH",
    )
    pause_worker_interval_seconds: int = Field(
        default=15,
        alias="PAUSE_WORKER_INTERVAL_SECONDS",
    )
    cors_origins: list[str] = Field(
        default=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
        ],
        alias="CORS_ORIGINS",
    )
    frontend_dist_dir: Path = Field(
        default=PROJECT_ROOT / "frontend" / "dist",
        alias="FRONTEND_DIST_DIR",
    )


def get_settings() -> Settings:
    """Instantiate validated application settings with PROJECT_ROOT-anchored paths."""
    settings = Settings()
    if not settings.sqlite_path.is_absolute():
        settings.sqlite_path = (PROJECT_ROOT / settings.sqlite_path).resolve()
    if not settings.frontend_dist_dir.is_absolute():
        settings.frontend_dist_dir = (PROJECT_ROOT / settings.frontend_dist_dir).resolve()
    return settings
