from __future__ import annotations

import os
from pathlib import Path

# Force the local fixture workbook before any app.settings import.
# Production defaults to the UNC share; tests must not depend on network access.
ROOT = Path(__file__).resolve().parents[1]
SOURCE_XLSX = ROOT / "data" / "Distributor_Broker_to_buy.xlsx"
os.environ["EXCEL_PATH"] = str(SOURCE_XLSX)
os.environ["DATA_SOURCE"] = "local"
os.environ.setdefault("APP_ENV", "development")

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client():
    from app.config import get_settings
    from app.main import app, data_source

    get_settings.cache_clear()
    data_source.settings = get_settings()
    data_source.state.version = None
    data_source.state.loaded_at = None
    data_source.state.stale = False
    data_source.state.source_reachable = None
    data_source.state.last_error = None
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def repo():
    from app.excel.repository import ExcelRepository

    repository = ExcelRepository()
    headers, rows = repository.load_from_path(SOURCE_XLSX, "Distributor_Broker to buy")
    repository.replace_dataset(rows, headers, source_path=str(SOURCE_XLSX), source_version="test", loaded_at=1.0)
    return repository
