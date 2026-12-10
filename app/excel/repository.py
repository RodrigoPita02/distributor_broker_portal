"""In-memory Excel repository with hierarchical filter support."""

from __future__ import annotations

import logging
from pathlib import Path
from threading import RLock
from typing import Any

from openpyxl import load_workbook

from .columns import (
    DISPLAY_COLUMNS,
    DROPDOWN_FILTERS,
    FILTER_COLUMNS,
    HIERARCHICAL_FILTERS,
    TEXT_FILTERS,
)
from .export import build_export_workbook
from .normalize import clean_header, contains_match, norm, serialise

logger = logging.getLogger(__name__)


class ExcelRepository:
    def __init__(self) -> None:
        self._lock = RLock()
        self.headers: list[str] = []
        self.rows: list[dict[str, Any]] = []
        self.source_path: str | None = None
        self.source_version: str | None = None
        self.loaded_at: float | None = None

    @property
    def is_loaded(self) -> bool:
        return bool(self.rows) or self.loaded_at is not None

    def replace_dataset(
        self,
        rows: list[dict[str, Any]],
        headers: list[str],
        *,
        source_path: str | None = None,
        source_version: str | None = None,
        loaded_at: float | None = None,
    ) -> None:
        with self._lock:
            self.rows = rows
            self.headers = headers
            self.source_path = source_path
            self.source_version = source_version
            self.loaded_at = loaded_at

    def load_from_path(self, path: Path, sheet_name: str) -> tuple[list[str], list[dict[str, Any]]]:
        if not path.exists():
            raise FileNotFoundError(f"Excel source not found: {path}")

        workbook = load_workbook(path, read_only=True, data_only=True)
        try:
            if sheet_name not in workbook.sheetnames:
                raise ValueError(f"Sheet '{sheet_name}' not found in workbook.")
            worksheet = workbook[sheet_name]
            raw_headers = next(worksheet.iter_rows(min_row=2, max_row=2, values_only=True))
            index_to_header = {
                index: clean_header(value)
                for index, value in enumerate(raw_headers)
                if clean_header(value)
            }
            allowed = [header for header in DISPLAY_COLUMNS if header in index_to_header.values()]
            indices = [(index, header) for index, header in index_to_header.items() if header in allowed]

            rows: list[dict[str, Any]] = []
            for row in worksheet.iter_rows(min_row=3, values_only=True):
                item = {
                    header: serialise(row[index] if index < len(row) else None)
                    for index, header in indices
                }
                if any(value is not None and str(value).strip() != "" for value in item.values()):
                    rows.append(item)
        finally:
            workbook.close()

        logger.info("Loaded %s rows / %s columns from %s", len(rows), len(allowed), path)
        return allowed, rows

    def _match_standard(self, row: dict[str, Any], filters: dict[str, Any], exclude: str | None) -> bool:
        for key, value in filters.items():
            if key == exclude or value in (None, "", []):
                continue
            if key in HIERARCHICAL_FILTERS:
                continue
            if key in TEXT_FILTERS:
                if not contains_match(row.get(FILTER_COLUMNS[key]), value):
                    return False
            elif key in DROPDOWN_FILTERS:
                selected = value if isinstance(value, list) else [value]
                selected_norm = {norm(item) for item in selected}
                if norm(row.get(FILTER_COLUMNS[key])) not in selected_norm:
                    return False
            elif key == "date_from":
                request_date = row.get("Date of Request")
                if not request_date or str(request_date)[:10] < str(value):
                    return False
            elif key == "date_to":
                request_date = row.get("Date of Request")
                if not request_date or str(request_date)[:10] > str(value):
                    return False
        return True

    def _apply_hierarchical(
        self,
        rows: list[dict[str, Any]],
        filters: dict[str, Any],
        exclude: str | None = None,
    ) -> list[dict[str, Any]]:
        matched = rows
        for key, (primary, fallback) in HIERARCHICAL_FILTERS.items():
            if key == exclude:
                continue
            value = filters.get(key)
            if value in (None, "", []):
                continue
            primary_hits = [row for row in matched if contains_match(row.get(primary), value)]
            if primary_hits:
                matched = primary_hits
            else:
                matched = [row for row in matched if contains_match(row.get(fallback), value)]
        return matched

    def filter_rows(self, filters: dict[str, Any], exclude: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            rows = list(self.rows)
            headers = list(self.headers)
        if not headers and not rows:
            raise RuntimeError("No workbook data is currently loaded.")

        base = [row for row in rows if self._match_standard(row, filters, exclude)]
        return self._apply_hierarchical(base, filters, exclude=exclude)

    def search(
        self,
        filters: dict[str, Any],
        page: int = 1,
        page_size: int = 50,
        sort_by: str = "Date of Request",
        sort_dir: str = "desc",
    ) -> dict[str, Any]:
        matched = self.filter_rows(filters)
        with self._lock:
            headers = list(self.headers)

        if sort_by in headers:
            reverse = sort_dir.lower() == "desc"
            matched.sort(key=lambda row: (row.get(sort_by) is None, norm(row.get(sort_by))), reverse=reverse)

        total = len(matched)
        pages = max(1, (total + page_size - 1) // page_size) if total else 1
        page = min(max(page, 1), pages)
        start = (page - 1) * page_size
        return {
            "rows": matched[start : start + page_size],
            "total": total,
            "page": page,
            "page_size": page_size,
            "pages": pages,
            "columns": headers,
        }

    def options(self, filters: dict[str, Any]) -> dict[str, list[str]]:
        result: dict[str, list[str]] = {}
        for key in DROPDOWN_FILTERS:
            column = FILTER_COLUMNS[key]
            matched = self.filter_rows(filters, exclude=key)
            values = {
                str(row.get(column)).strip()
                for row in matched
                if row.get(column) not in (None, "")
            }
            result[key] = sorted(values, key=str.casefold)
        return result

    def export(self, filters: dict[str, Any], max_rows: int) -> bytes:
        rows = self.filter_rows(filters)
        if not rows:
            raise ValueError("No results match the selected filters. Nothing to export.")
        if len(rows) > max_rows:
            raise ValueError(f"Export exceeds the configured limit of {max_rows:,} rows.")
        with self._lock:
            headers = list(self.headers)
        return build_export_workbook(headers, rows, filters)
