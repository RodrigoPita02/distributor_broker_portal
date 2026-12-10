from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from app.config import Settings
from app.excel.repository import ExcelRepository
from app.services.data_source import DataSourceService, DataUnavailableError
from app.services.graph_auth import GraphAuthService
from app.services.sharepoint import SharePointService

ROOT = Path(__file__).resolve().parents[1]
SOURCE_XLSX = ROOT / "data" / "Distributor_Broker_to_buy.xlsx"


def _settings(tmp_path: Path, **overrides) -> Settings:
    values = {
        "app_env": "development",
        "data_source": "sharepoint",
        "excel_path": str(SOURCE_XLSX),
        "sheet_name": "Distributor_Broker to buy",
        "cache_dir": str(tmp_path / "cache"),
        "cache_ttl_seconds": 60,
        "graph_tenant_id": "tenant",
        "graph_client_id": "client",
        "graph_client_secret": "secret",
        "sharepoint_site_id": "site",
        "sharepoint_file_path": "Shared Documents/Distributor_Broker_to_buy.xlsx",
        "graph_timeout_seconds": 5,
        "graph_retry_count": 1,
    }
    values.update(overrides)
    return Settings(**values)


def test_graph_client_credentials_token():
    def handler(request: httpx.Request) -> httpx.Response:
        assert "login.microsoftonline.com" in str(request.url)
        return httpx.Response(200, json={"access_token": "token-123", "expires_in": 3600})

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    auth = GraphAuthService(_settings(Path(".")), client=client)
    assert auth.get_token() == "token-123"
    assert auth.get_token() == "token-123"  # cached


def test_sharepoint_download_and_etag(tmp_path):
    content = SOURCE_XLSX.read_bytes()

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "oauth2/v2.0/token" in url:
            return httpx.Response(200, json={"access_token": "abc", "expires_in": 3600})
        if url.endswith(":content") or "/content" in url:
            return httpx.Response(200, content=content)
        return httpx.Response(
            200,
            json={
                "eTag": '"etag-v1"',
                "name": "Distributor_Broker_to_buy.xlsx",
                "size": len(content),
                "lastModifiedDateTime": "2024-01-01T00:00:00Z",
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    settings = _settings(tmp_path)
    service = SharePointService(settings, client=client)
    meta = service.get_metadata()
    assert meta.etag == '"etag-v1"'
    remote = service.download()
    assert remote.content.startswith(b"PK")
    assert remote.metadata.etag == '"etag-v1"'


def test_cache_reuses_version_and_survives_outage(tmp_path):
    content = SOURCE_XLSX.read_bytes()
    state = {"down": False}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "oauth2/v2.0/token" in url:
            return httpx.Response(200, json={"access_token": "abc", "expires_in": 3600})
        if state["down"]:
            return httpx.Response(503, json={"error": "down"})
        if "/content" in url:
            return httpx.Response(200, content=content)
        return httpx.Response(
            200,
            json={"eTag": '"etag-stable"', "name": "book.xlsx", "size": len(content)},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    settings = _settings(tmp_path, cache_ttl_seconds=3600)
    sp = SharePointService(settings, client=client)
    ds = DataSourceService(settings, repository=ExcelRepository(), sharepoint=sp)

    first = ds.load_sharepoint(force=True)
    assert first.rows > 0
    assert first.version == '"etag-stable"'

    second = ds.load_sharepoint(force=False)
    assert second.version == first.version
    assert second.stale is False

    # Force refresh while SharePoint is down: keep last valid cache.
    state["down"] = True
    third = ds.load_sharepoint(force=True)
    assert third.stale is True
    assert third.rows == first.rows


def test_invalid_download_does_not_replace_cache(tmp_path):
    good = SOURCE_XLSX.read_bytes()
    state = {"mode": "good"}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "oauth2/v2.0/token" in url:
            return httpx.Response(200, json={"access_token": "abc", "expires_in": 3600})
        if "/content" in url:
            if state["mode"] == "good":
                return httpx.Response(200, content=good)
            return httpx.Response(200, content=b"not-an-xlsx")
        etag = '"v1"' if state["mode"] == "good" else '"v2-bad"'
        return httpx.Response(200, json={"eTag": etag, "name": "book.xlsx", "size": 10})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    settings = _settings(tmp_path)
    sp = SharePointService(settings, client=client)
    ds = DataSourceService(settings, repository=ExcelRepository(), sharepoint=sp)
    first = ds.load_sharepoint(force=True)
    assert first.version == '"v1"'

    state["mode"] = "bad"
    second = ds.load_sharepoint(force=True)
    assert second.stale is True
    assert second.version == '"v1"'
    assert second.rows == first.rows


def test_no_cache_and_sharepoint_down_raises(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        if "oauth2/v2.0/token" in str(request.url):
            return httpx.Response(200, json={"access_token": "abc", "expires_in": 3600})
        return httpx.Response(503, json={"error": "down"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    settings = _settings(tmp_path)
    sp = SharePointService(settings, client=client)
    ds = DataSourceService(settings, repository=ExcelRepository(), sharepoint=sp)
    with pytest.raises(DataUnavailableError):
        ds.load_sharepoint(force=True)
