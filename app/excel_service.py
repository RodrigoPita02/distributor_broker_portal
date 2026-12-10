from __future__ import annotations
from datetime import date, datetime
from io import BytesIO
from pathlib import Path
from threading import RLock
from time import time
from typing import Any
import re
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

FILTER_COLUMNS = {
    "req": "REQ#",
    "request_date": "Date of Request",
    "requester": "Requester",
    "plant": "Plant",
    "original_supplier": "Original Supplier",
    "visteon_part_number": "Visteon Part Number",
    "manufacturer_part_number": "Manufacturer Part Number",
    "mpn_alternate": "MPN Alternate",
    "alternative_supplier": "Alternative Supplier",
}
DROPDOWN_FILTERS = {"requester", "plant", "original_supplier", "alternative_supplier"}
TEXT_FILTERS = {"req", "visteon_part_number", "manufacturer_part_number", "mpn_alternate"}
DISPLAY_COLUMNS = [
    "REQ#", "REQ Status", "Date of Request", "Quote date", "Requester", "Plant",
    "Line Impact (in days)", "Original Supplier", "Visteon Part Number",
    "Manufacturer Part Number", "MPN Alternate", "Alternative Supplier", "QTY Requested",
    "Comments from Requester", "Qty Available", "Broker/Distributor", "Supplier Code",
    "Unit Price USD", "Unit Price EUR", "Lead Time", "Date Code", "Standard Cost",
    "Total Broker Price ($)", "Total Production Price ($)", "PPV ($)", "Comments"
]

def clean_header(v: Any) -> str:
    return re.sub(r"\s+", " ", str(v or "")).strip()

def serialise(v: Any) -> Any:
    if isinstance(v, datetime): return v.isoformat(timespec="seconds")
    if isinstance(v, date): return v.isoformat()
    return v

def norm(v: Any) -> str:
    return str(v or "").strip().casefold()

class ExcelRepository:
    def __init__(self, path: Path, sheet_name: str, cache_seconds: int = 300):
        self.path, self.sheet_name, self.cache_seconds = path, sheet_name, cache_seconds
        self._lock, self._loaded_at, self._mtime = RLock(), 0.0, -1.0
        self.headers: list[str] = []
        self.rows: list[dict[str, Any]] = []

    def _needs_reload(self) -> bool:
        return not self.rows or time() - self._loaded_at > self.cache_seconds or self.path.stat().st_mtime != self._mtime

    def load(self, force: bool = False) -> None:
        with self._lock:
            if not force and not self._needs_reload(): return
            if not self.path.exists(): raise FileNotFoundError(f"Excel source not found: {self.path}")
            wb = load_workbook(self.path, read_only=True, data_only=True)
            if self.sheet_name not in wb.sheetnames: raise ValueError(f"Sheet '{self.sheet_name}' not found")
            ws = wb[self.sheet_name]
            raw_headers = next(ws.iter_rows(min_row=2, max_row=2, values_only=True))
            index_to_header = {i: clean_header(v) for i, v in enumerate(raw_headers) if clean_header(v)}
            allowed = [h for h in DISPLAY_COLUMNS if h in index_to_header.values()]
            indices = [(i, h) for i, h in index_to_header.items() if h in allowed]
            rows = []
            for row in ws.iter_rows(min_row=3, values_only=True):
                item = {
                    h: serialise(row[i] if i < len(row) else None)
                    for i, h in indices
                }
                # Ignora linhas visualmente vazias criadas pela formatação do Excel.
                has_visible_value = any(
                    value is not None and str(value).strip() != ""
                    for value in item.values()
                )
                if has_visible_value:
                    rows.append(item)
            wb.close()
            self.headers, self.rows = allowed, rows
            self._loaded_at, self._mtime = time(), self.path.stat().st_mtime

    def _matches(self, row: dict[str, Any], filters: dict[str, Any], exclude: str | None = None) -> bool:
        for key, value in filters.items():
            if key == exclude or value in (None, "", []): continue
            if key in TEXT_FILTERS:
                if norm(value) not in norm(row.get(FILTER_COLUMNS[key])): return False
            elif key in DROPDOWN_FILTERS:
                selected = value if isinstance(value, list) else [value]
                if norm(row.get(FILTER_COLUMNS[key])) not in {norm(x) for x in selected}: return False
            elif key == "date_from":
                if not row.get("Date of Request") or str(row["Date of Request"])[:10] < str(value): return False
            elif key == "date_to":
                if not row.get("Date of Request") or str(row["Date of Request"])[:10] > str(value): return False
        return True

    def search(self, filters: dict[str, Any], page: int = 1, page_size: int = 50, sort_by: str = "Date of Request", sort_dir: str = "desc", all_rows: bool = False) -> dict[str, Any]:
        self.load()
        matched = [r for r in self.rows if self._matches(r, filters)]
        if sort_by in self.headers:
            matched.sort(key=lambda r: (r.get(sort_by) is None, norm(r.get(sort_by))), reverse=sort_dir == "desc")
        total = len(matched)
        if all_rows:
            return {"rows": matched, "total": total, "page": 1, "page_size": total, "pages": 1, "columns": self.headers}
        start = (page - 1) * page_size
        return {"rows": matched[start:start + page_size], "total": total, "page": page, "page_size": page_size, "pages": max(1, (total + page_size - 1)//page_size), "columns": self.headers}

    def options(self, filters: dict[str, Any]) -> dict[str, list[str]]:
        self.load(); out = {}
        for key in DROPDOWN_FILTERS:
            values = {str(r.get(FILTER_COLUMNS[key])).strip() for r in self.rows if r.get(FILTER_COLUMNS[key]) not in (None, "") and self._matches(r, filters, exclude=key)}
            out[key] = sorted(values, key=str.casefold)
        return out

    def export(self, filters: dict[str, Any], max_rows: int) -> bytes:
        self.load(); rows = [r for r in self.rows if self._matches(r, filters)]
        if len(rows) > max_rows: raise ValueError(f"Export exceeds limit of {max_rows:,} rows")
        wb = Workbook(); ws = wb.active; ws.title = "Filtered Results"
        ws.append(self.headers)
        for r in rows:
            values = []
            for h in self.headers:
                value = r.get(h)
                if h in {"Date of Request", "Quote date"} and isinstance(value, str):
                    try: value = datetime.fromisoformat(value)
                    except ValueError: pass
                values.append(value)
            ws.append(values)
        fill = PatternFill("solid", fgColor="17365D")
        for c in ws[1]: c.font = Font(color="FFFFFF", bold=True); c.fill = fill; c.alignment = Alignment(wrap_text=True)
        ws.freeze_panes = "A2"; ws.auto_filter.ref = ws.dimensions
        for header in {"Date of Request", "Quote date"}:
            if header in self.headers:
                col = self.headers.index(header) + 1
                for cell in ws.iter_cols(min_col=col, max_col=col, min_row=2, max_row=ws.max_row):
                    for item in cell: item.number_format = "m/d/yyyy"
        if rows:
            tab = Table(displayName="FilteredResults", ref=ws.dimensions)
            tab.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
            ws.add_table(tab)
        for i,h in enumerate(self.headers,1):
            vals=[len(str(h))]+[len(str(r.get(h) or "")) for r in rows[:500]]
            ws.column_dimensions[get_column_letter(i)].width=min(max(vals)+2,45)
        meta=wb.create_sheet("Applied Filters"); meta.append(["Filter","Value"])
        for k,v in filters.items():
            if v not in (None,"",[]): meta.append([k, ", ".join(v) if isinstance(v,list) else str(v)])
        meta.append(["Generated at", datetime.now().isoformat(timespec="seconds")]); meta.append(["Rows",len(rows)])
        for c in meta[1]: c.font=Font(bold=True,color="FFFFFF"); c.fill=fill
        bio=BytesIO(); wb.save(bio); return bio.getvalue()
