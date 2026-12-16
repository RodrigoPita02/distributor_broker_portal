from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from app.config import Settings, resolve_path
from app.excel.repository import ExcelRepository
from app.services.data_source import DataSourceService, DataUnavailableError

ROOT = Path(__file__).resolve().parents[1]
SOURCE_XLSX = ROOT / "data" / "Distributor_Broker_to_buy.xlsx"


def _local_settings(tmp_path: Path, excel_path: Path | None = None, **overrides) -> Settings:
    values = {
        "app_env": "development",
        "data_source": "local",
        "excel_path": str(excel_path or SOURCE_XLSX),
        "sheet_name": "Distributor_Broker to buy",
        "cache_dir": str(tmp_path / "cache"),
        "cache_ttl_seconds": 3600,
    }
    values.update(overrides)
    return Settings(**values)


def test_resolve_path_keeps_unc():
    unc = r"\\pavpd086\S3C\Distributor_Broker to buy.xlsx"
    resolved = resolve_path(unc)
    assert str(resolved) == unc
    assert resolved.is_absolute()


def test_resolve_path_forward_slash_unc():
    resolved = resolve_path("//pavpd086/S3C/Distributor_Broker to buy.xlsx")
    assert str(resolved).startswith("\\\\pavpd086\\")


def test_load_local_copies_to_cache_and_reuses_version(tmp_path):
    settings = _local_settings(tmp_path)
    ds = DataSourceService(settings, repository=ExcelRepository())

    first = ds.load_local(force=True)
    assert first.rows > 0
    assert first.stale is False
    cache_file = settings.resolved_cache_dir / "workbook_cache.xlsx"
    assert cache_file.exists()
    assert cache_file.stat().st_size > 0

    second = ds.load_local(force=False)
    assert second.version == first.version
    assert second.rows == first.rows


def test_load_local_missing_source_raises_without_cache(tmp_path):
    missing = tmp_path / "does-not-exist.xlsx"
    settings = _local_settings(tmp_path, excel_path=missing)
    ds = DataSourceService(settings, repository=ExcelRepository())
    with pytest.raises(DataUnavailableError) as exc:
        ds.load_local(force=True)
    assert "not found" in str(exc.value).lower() or "unavailable" in str(exc.value).lower()


def test_load_local_permission_error_recovers_from_cache(tmp_path):
    settings = _local_settings(tmp_path)
    ds = DataSourceService(settings, repository=ExcelRepository())
    first = ds.load_local(force=True)
    assert first.rows > 0

    with patch.object(ds, "_source_version", side_effect=PermissionError("denied")):
        recovered = ds.load_local(force=True)

    assert recovered.stale is True
    assert recovered.rows == first.rows


def test_load_local_oserror_without_cache_raises(tmp_path):
    remote = tmp_path / "remote.xlsx"
    settings = _local_settings(tmp_path, excel_path=remote)
    ds = DataSourceService(settings, repository=ExcelRepository())

    with patch.object(ds, "_source_version", side_effect=OSError(53, "network path not found")):
        with pytest.raises(DataUnavailableError) as exc:
            ds.load_local(force=True)
    assert "unavailable" in str(exc.value).lower() or "permission" in str(exc.value).lower()


def test_health_includes_configured_excel_path(tmp_path):
    settings = _local_settings(tmp_path)
    ds = DataSourceService(settings, repository=ExcelRepository())
    payload = ds.health()
    assert payload["status"] in {"ok", "degraded"}
    assert payload["configured_excel_path"] == str(SOURCE_XLSX.resolve()) or payload[
        "configured_excel_path"
    ] == str(SOURCE_XLSX)
    assert payload["source_reachable"] is True
