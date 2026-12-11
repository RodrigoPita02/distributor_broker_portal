from __future__ import annotations

import zipfile
from io import BytesIO

import pytest
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from app.excel.columns import DISPLAY_COLUMNS, EXPORT_COLUMNS, EXPORT_EXCLUDE_COLUMNS
from app.excel.export import ExportValidationError, build_export_workbook, validate_export_bytes


def test_export_without_filters_is_valid(repo):
    payload = repo.export({}, max_rows=20000)
    assert payload.startswith(b"PK")
    with zipfile.ZipFile(BytesIO(payload)) as archive:
        assert archive.testzip() is None
    workbook = load_workbook(BytesIO(payload))
    assert workbook.sheetnames == ["Filtered Results", "Applied Filters"]
    worksheet = workbook["Filtered Results"]
    headers = [cell.value for cell in worksheet[1]]
    expected = [column for column in EXPORT_COLUMNS if column in repo.headers]
    assert headers == expected
    assert all(column in DISPLAY_COLUMNS for column in headers)
    assert "Original Supplier" in headers
    assert "Alternative Supplier" in headers
    assert "MPN Alternate" in headers
    for excluded in EXPORT_EXCLUDE_COLUMNS:
        assert excluded not in headers
        assert excluded in repo.headers  # still present in source/UI dataset
    assert worksheet.freeze_panes == "A2"
    expected_filter = f"A1:{get_column_letter(len(headers))}{worksheet.max_row}"
    assert worksheet.auto_filter.ref == expected_filter
    assert worksheet.max_row - 1 == repo.search({}, page=1, page_size=25)["total"]
    workbook.close()


def test_export_omits_yellow_reference_columns_only(repo):
    payload = repo.export({"req": "Q072637"}, max_rows=20000)
    workbook = load_workbook(BytesIO(payload))
    headers = [cell.value for cell in workbook["Filtered Results"][1]]
    assert headers == [column for column in EXPORT_COLUMNS if column in repo.headers]
    assert "REQ Status" not in headers
    assert "Line Impact (in days)" not in headers
    assert "Unit Price EUR" not in headers
    assert "Total Broker Price ($)" not in headers
    assert "Total Production Price ($)" not in headers
    assert "Unit Price USD" in headers
    assert "PPV ($)" in headers
    assert "Applied Filters" in workbook.sheetnames
    workbook.close()


def test_export_with_filters_and_metadata(repo):
    filters = {"req": "Q072637", "plant": "REYNOSA"}
    payload = repo.export(filters, max_rows=20000)
    workbook = load_workbook(BytesIO(payload))
    results = workbook["Filtered Results"]
    assert results.max_row >= 2
    meta = {
        row[0]: row[1]
        for row in workbook["Applied Filters"].iter_rows(min_row=2, values_only=True)
        if row[0] not in {"Generated at", "Rows"}
    }
    assert meta["req"] == "Q072637"
    assert meta["plant"] == "REYNOSA"
    workbook.close()


def test_export_zero_results_rejected(repo):
    with pytest.raises(ValueError, match="Nothing to export"):
        repo.export({"req": "NO-SUCH-REQ-ZZZ"}, max_rows=20000)


def test_export_respects_limit(repo):
    with pytest.raises(ValueError, match="exceeds the configured limit"):
        repo.export({}, max_rows=1)


def test_export_dates_and_special_headers(repo):
    payload = repo.export({"req": "Q072637"}, max_rows=20000)
    workbook = load_workbook(BytesIO(payload))
    worksheet = workbook["Filtered Results"]
    headers = [cell.value for cell in worksheet[1]]
    assert "REQ#" in headers
    assert "PPV ($)" in headers
    date_col = headers.index("Date of Request") + 1
    cell = worksheet.cell(2, date_col)
    assert cell.number_format == "m/d/yyyy"
    workbook.close()


def test_export_number_formats_and_alignment(repo):
    payload = repo.export({"req": "Q072637"}, max_rows=20000)
    workbook = load_workbook(BytesIO(payload))
    worksheet = workbook["Filtered Results"]
    headers = [cell.value for cell in worksheet[1]]

    def col(name: str) -> int:
        return headers.index(name) + 1

    assert worksheet.cell(2, col("PPV ($)")).number_format == "#,##0"
    assert worksheet.cell(2, col("QTY Requested")).number_format == "#,##0"
    assert worksheet.cell(2, col("Qty Available")).number_format == "#,##0"
    assert worksheet.cell(2, col("Unit Price USD")).number_format == "#,##0.000"
    assert worksheet.cell(2, col("Standard Cost")).number_format == "#,##0.000"

    assert worksheet.cell(1, col("Plant")).alignment.horizontal == "center"
    assert worksheet.cell(2, col("Plant")).alignment.horizontal == "center"
    assert worksheet.cell(2, col("Comments")).alignment.horizontal == "left"
    assert worksheet.cell(2, col("Comments from Requester")).alignment.horizontal == "left"
    workbook.close()


def test_export_validation_detects_header_mismatch():
    payload = build_export_workbook(
        ["REQ#", "Plant"],
        [{"REQ#": "Q1", "Plant": "A"}],
        {"plant": "A"},
    )
    with pytest.raises(ExportValidationError):
        validate_export_bytes(payload, ["REQ#", "Wrong"], 1, {"plant": "A"})


def test_api_export_http_headers(client):
    response = client.post("/api/export", json={"filters": {"req": "Q072637"}})
    assert response.status_code == 200
    assert "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" in response.headers["content-type"]
    assert "attachment; filename=" in response.headers["content-disposition"]
    assert response.content.startswith(b"PK")
    workbook = load_workbook(BytesIO(response.content))
    assert "Filtered Results" in workbook.sheetnames
    workbook.close()


def test_api_export_zero_results(client):
    response = client.post("/api/export", json={"filters": {"req": "NO-SUCH-REQ-ZZZ"}})
    assert response.status_code == 400
    assert "Nothing to export" in response.json()["detail"]
