from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
SOURCE_XLSX = ROOT / "data" / "Distributor_Broker_to_buy.xlsx"


@pytest.fixture()
def client():
    from app.main import app, data_source

    data_source.state.version = None
    data_source.state.loaded_at = None
    data_source.state.stale = False
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def repo():
    from app.excel.repository import ExcelRepository

    repository = ExcelRepository()
    headers, rows = repository.load_from_path(SOURCE_XLSX, "Distributor_Broker to buy")
    repository.replace_dataset(rows, headers, source_path=str(SOURCE_XLSX), source_version="test", loaded_at=1.0)
    return repository
