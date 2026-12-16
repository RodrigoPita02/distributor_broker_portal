"""API request / response models."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator


class FilterRequest(BaseModel):
    filters: dict[str, Any] = Field(default_factory=dict)

    @field_validator("filters")
    @classmethod
    def clean_filters(cls, value: dict[str, Any]) -> dict[str, Any]:
        allowed = {
            "req",
            "date_from",
            "date_to",
            "requester",
            "plant",
            "supplier",
            "visteon_part_number",
            "manufacturer_part_number",
        }
        cleaned: dict[str, Any] = {}
        for key, raw in value.items():
            if key not in allowed or raw in (None, "", []):
                continue
            if isinstance(raw, str):
                text = raw.strip()
                if text:
                    cleaned[key] = text
            elif isinstance(raw, list):
                items = [str(item).strip() for item in raw if str(item).strip()]
                if items:
                    cleaned[key] = items
            else:
                cleaned[key] = raw
        return cleaned


class SearchRequest(FilterRequest):
    page: int = Field(1, ge=1)
    page_size: int = Field(50, ge=10, le=200)
    sort_by: str = "Date of Request"
    sort_dir: str = "desc"

    @field_validator("sort_dir")
    @classmethod
    def normalize_sort_dir(cls, value: str) -> str:
        normalized = value.lower().strip()
        if normalized not in {"asc", "desc"}:
            raise ValueError("sort_dir must be 'asc' or 'desc'")
        return normalized


class HealthResponse(BaseModel):
    status: str
    app_env: str
    data_source: str
    sheet: str
    rows: int
    columns: int
    source_path: str | None = None
    configured_excel_path: str | None = None
    source_version: str | None = None
    last_loaded: float | None = None
    last_success_at: float | None = None
    cache_stale: bool = False
    source_reachable: bool | None = None
    sharepoint_configured: bool = False
    sharepoint_reachable: bool | None = None
    message: str | None = None
