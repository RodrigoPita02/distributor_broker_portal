"""Excel export with post-generation integrity validation."""

from __future__ import annotations

import logging
import zipfile
from datetime import datetime
from io import BytesIO
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .columns import DATE_COLUMNS, EXPORT_COLUMNS, EXPORT_EXCLUDE_COLUMNS
from .normalize import cell_for_export

logger = logging.getLogger(__name__)

HEADER_FILL = PatternFill("solid", fgColor="17365D")
HEADER_FONT = Font(color="FFFFFF", bold=True)
DATE_FORMAT = "m/d/yyyy"


class ExportValidationError(ValueError):
    """Raised when a generated workbook fails integrity checks."""


def build_export_workbook(
    headers: list[str],
    rows: list[dict[str, Any]],
    filters: dict[str, Any],
) -> bytes:
    """Build a validated .xlsx payload for filtered results.

    Uses auto-filter + freeze panes instead of Excel Tables. Tables are a
    known source of Excel repair prompts when headers contain characters such
    as ``#`` or ``$`` (present in this dataset: REQ#, PPV ($), etc.).
    """
    if not rows:
        raise ValueError("No results match the selected filters. Nothing to export.")

    # Export uses a dedicated column contract so source/UI columns can remain intact.
    available = set(headers)
    export_headers = [h for h in EXPORT_COLUMNS if h in available]
    if not export_headers:
        export_headers = [h for h in headers if h not in EXPORT_EXCLUDE_COLUMNS]
    if not export_headers:
        raise ValueError("No exportable columns are available for the current workbook.")

    wb = Workbook()
    ws = wb.active
    ws.title = "Filtered Results"
    ws.append(export_headers)

    for row in rows:
        ws.append([cell_for_export(h, row.get(h)) for h in export_headers])

    for cell in ws[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(wrap_text=True, vertical="center")

    ws.freeze_panes = "A2"
    last_row = ws.max_row
    last_col = ws.max_column
    ws.auto_filter.ref = f"A1:{get_column_letter(last_col)}{last_row}"

    for header in DATE_COLUMNS:
        if header not in export_headers:
            continue
        col = export_headers.index(header) + 1
        for cell in ws.iter_cols(min_col=col, max_col=col, min_row=2, max_row=last_row):
            for item in cell:
                if item.value is not None:
                    item.number_format = DATE_FORMAT

    for index, header in enumerate(export_headers, start=1):
        sample = [len(str(header))]
        for row in rows[:500]:
            value = row.get(header)
            sample.append(len(str(value)) if value is not None else 0)
        ws.column_dimensions[get_column_letter(index)].width = min(max(sample) + 2, 45)

    meta = wb.create_sheet("Applied Filters")
    meta.append(["Filter", "Value"])
    for key, value in filters.items():
        if value in (None, "", []):
            continue
        display = ", ".join(str(v) for v in value) if isinstance(value, list) else str(value)
        meta.append([key, display])
    meta.append(["Generated at", datetime.now().isoformat(timespec="seconds")])
    meta.append(["Rows", len(rows)])
    for cell in meta[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
    meta.column_dimensions["A"].width = 28
    meta.column_dimensions["B"].width = 60

    buffer = BytesIO()
    wb.save(buffer)
    wb.close()
    payload = buffer.getvalue()
    validate_export_bytes(payload, export_headers, len(rows), filters)
    return payload


def validate_export_bytes(
    payload: bytes,
    expected_headers: list[str],
    expected_rows: int,
    filters: dict[str, Any],
) -> None:
    """Re-open the workbook and verify structure / ZIP integrity."""
    if not payload.startswith(b"PK"):
        raise ExportValidationError("Export payload is not a valid ZIP/XLSX container.")

    with zipfile.ZipFile(BytesIO(payload)) as archive:
        bad = archive.testzip()
        if bad is not None:
            raise ExportValidationError(f"Corrupt ZIP member detected: {bad}")
        names = set(archive.namelist())
        required = {"[Content_Types].xml", "xl/workbook.xml"}
        missing = required - names
        if missing:
            raise ExportValidationError(f"Missing required XLSX parts: {sorted(missing)}")

    workbook = load_workbook(BytesIO(payload), read_only=False, data_only=False)
    try:
        if "Filtered Results" not in workbook.sheetnames:
            raise ExportValidationError("Missing worksheet 'Filtered Results'.")
        if "Applied Filters" not in workbook.sheetnames:
            raise ExportValidationError("Missing worksheet 'Applied Filters'.")

        results = workbook["Filtered Results"]
        headers = [cell.value for cell in next(results.iter_rows(min_row=1, max_row=1))]
        if headers != expected_headers:
            raise ExportValidationError("Export headers do not match EXPORT_COLUMNS contract.")
        for excluded in EXPORT_EXCLUDE_COLUMNS:
            if excluded in headers:
                raise ExportValidationError(f"Excluded column unexpectedly present in export: {excluded}")

        data_rows = results.max_row - 1
        if data_rows != expected_rows:
            raise ExportValidationError(
                f"Export row count mismatch: expected {expected_rows}, found {data_rows}."
            )

        if results.freeze_panes != "A2":
            raise ExportValidationError("Freeze panes were not applied correctly.")

        meta = workbook["Applied Filters"]
        meta_values = {
            str(row[0].value): row[1].value
            for row in meta.iter_rows(min_row=2, values_only=False)
            if row[0].value not in (None, "Generated at", "Rows")
        }
        for key, value in filters.items():
            if value in (None, "", []):
                continue
            expected = ", ".join(str(v) for v in value) if isinstance(value, list) else str(value)
            if str(meta_values.get(key, "")) != expected:
                raise ExportValidationError(f"Applied filter metadata mismatch for '{key}'.")
    finally:
        workbook.close()

    logger.debug("Export validation passed (%s rows).", expected_rows)
