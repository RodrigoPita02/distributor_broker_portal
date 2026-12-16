"""Centralised application settings."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[1]

# Production workbook on the Visteon file share (UNC — never use mapped drives).
DEFAULT_EXCEL_PATH = r"\\pavpd086\S3C\Distributor_Broker to buy.xlsx"
DEFAULT_SHEET_NAME = "Distributor_Broker to buy"


def resolve_path(value: str, *, base: Path = ROOT_DIR) -> Path:
    """Resolve relative paths against the project root; keep UNC/absolute as-is."""
    raw = (value or "").strip().strip('"').strip("'")
    if not raw:
        return base
    # Normalise forward-slash UNC forms (e.g. //server/share/file.xlsx).
    if raw.startswith("//") and not raw.startswith("\\\\"):
        raw = "\\\\" + raw[2:].replace("/", "\\")
    path = Path(raw)
    if path.is_absolute() or raw.startswith("\\\\"):
        return path
    return base / path


class Settings(BaseSettings):
    app_env: Literal["development", "uat", "production"] = "development"
    app_title: str = "Distributor & Broker Portal"
    log_level: str = "INFO"

    # Workbook source (UNC share in production; override locally for offline work).
    excel_path: str = DEFAULT_EXCEL_PATH
    sheet_name: str = DEFAULT_SHEET_NAME

    # Data source mode.
    data_source: Literal["local", "sharepoint"] = "local"

    # Microsoft Graph / SharePoint (application permissions — optional).
    graph_tenant_id: str = ""
    graph_client_id: str = ""
    graph_client_secret: str = ""
    graph_use_managed_identity: bool = False
    sharepoint_site_id: str = ""
    sharepoint_drive_id: str = ""
    sharepoint_file_path: str = ""
    graph_timeout_seconds: float = 30.0
    graph_retry_count: int = 3

    # Cache / operational limits.
    cache_ttl_seconds: int = 300
    cache_dir: str = "data/cache"
    max_export_rows: int = 20000
    max_page_size: int = 200

    # Server (bind to localhost when behind IIS reverse proxy).
    host: str = "127.0.0.1"
    port: int = 8000
    allowed_hosts: str = "*"
    cors_origins: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @field_validator("log_level")
    @classmethod
    def upper_log_level(cls, value: str) -> str:
        return value.upper()

    @property
    def resolved_excel_path(self) -> Path:
        return resolve_path(self.excel_path)

    @property
    def resolved_cache_dir(self) -> Path:
        return resolve_path(self.cache_dir)

    @property
    def resolved_log_dir(self) -> Path:
        return ROOT_DIR / "logs"

    @property
    def sharepoint_configured(self) -> bool:
        has_identity = self.graph_use_managed_identity or (
            bool(self.graph_tenant_id)
            and bool(self.graph_client_id)
            and bool(self.graph_client_secret)
        )
        has_file = bool(self.sharepoint_site_id) and bool(self.sharepoint_file_path)
        return has_identity and has_file

    @property
    def allowed_hosts_list(self) -> list[str]:
        return [item.strip() for item in self.allowed_hosts.split(",") if item.strip()]

    @property
    def cors_origins_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
