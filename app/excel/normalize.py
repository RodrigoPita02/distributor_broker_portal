"""Value normalisation helpers shared by load, filter and export."""

from __future__ import annotations

import math
import re
from datetime import date, datetime
from typing import Any

# XML 1.0 illegal control characters (except tab, LF, CR).
_ILLEGAL_XML_RE = re.compile(r"[\x00-\x08\x0B\x0C\x0E-\x1F]")


def clean_header(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def norm(value: Any) -> str:
    return str(value or "").strip().casefold()


def serialise(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat(timespec="seconds")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    if isinstance(value, str):
        return sanitize_text(value)
    return value


def sanitize_text(value: str) -> str:
    return _ILLEGAL_XML_RE.sub("", value)


def contains_match(haystack: Any, needle: Any) -> bool:
    needle_n = norm(needle)
    if not needle_n:
        return True
    return needle_n in norm(haystack)


def exact_match(haystack: Any, needle: Any) -> bool:
    return norm(haystack) == norm(needle)


def parse_iso_date(value: Any) -> datetime | date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def cell_for_export(header: str, value: Any) -> Any:
    """Convert stored values into Excel-safe cell values."""
    if value is None:
        return None
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    if header in {"Date of Request", "Quote date"}:
        parsed = parse_iso_date(value)
        if parsed is not None:
            return parsed
    if isinstance(value, str):
        cleaned = sanitize_text(value).strip()
        return cleaned if cleaned != "" else None
    return value
