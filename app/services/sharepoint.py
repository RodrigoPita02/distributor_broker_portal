"""SharePoint file access via Microsoft Graph."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from urllib.parse import quote

import httpx

from app.config import Settings
from app.services.graph_auth import GraphAuthError, GraphAuthService

logger = logging.getLogger(__name__)


class SharePointError(RuntimeError):
    """Raised when SharePoint / Graph file operations fail."""


@dataclass
class RemoteFileMetadata:
    etag: str
    name: str
    size: int
    last_modified: str | None


@dataclass
class RemoteFile:
    content: bytes
    metadata: RemoteFileMetadata


class SharePointService:
    def __init__(
        self,
        settings: Settings,
        auth: GraphAuthService | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self.settings = settings
        self._client = client
        self._owns_client = client is None
        self.auth = auth or GraphAuthService(settings, client=client)

    def _http(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(timeout=self.settings.graph_timeout_seconds)
        return self._client

    def close(self) -> None:
        self.auth.close()
        if self._owns_client and self._client is not None:
            self._client.close()
            self._client = None

    def _item_url(self) -> str:
        site_id = self.settings.sharepoint_site_id
        file_path = self.settings.sharepoint_file_path.lstrip("/")
        encoded = quote(file_path)
        if self.settings.sharepoint_drive_id:
            drive_id = self.settings.sharepoint_drive_id
            return f"https://graph.microsoft.com/v1.0/sites/{site_id}/drives/{drive_id}/root:/{encoded}"
        return f"https://graph.microsoft.com/v1.0/sites/{site_id}/drive/root:/{encoded}"

    def _request(self, method: str, url: str, **kwargs) -> httpx.Response:
        retries = max(0, self.settings.graph_retry_count)
        last_error: Exception | None = None
        for attempt in range(retries + 1):
            try:
                token = self.auth.get_token()
                headers = kwargs.pop("headers", {})
                headers["Authorization"] = f"Bearer {token}"
                response = self._http().request(method, url, headers=headers, **kwargs)
                if response.status_code in {429, 500, 502, 503, 504} and attempt < retries:
                    time.sleep(min(2 ** attempt, 8))
                    continue
                return response
            except (httpx.HTTPError, GraphAuthError) as exc:
                last_error = exc
                if attempt >= retries:
                    break
                time.sleep(min(2 ** attempt, 8))
        raise SharePointError(f"SharePoint request failed: {last_error}")

    def get_metadata(self) -> RemoteFileMetadata:
        url = self._item_url()
        response = self._request("GET", url)
        if response.status_code >= 400:
            logger.error("SharePoint metadata failed with status %s", response.status_code)
            raise SharePointError("Unable to read SharePoint file metadata.")
        payload = response.json()
        etag = str(payload.get("eTag") or payload.get("cTag") or payload.get("id") or "")
        if not etag:
            raise SharePointError("SharePoint response did not include a version identifier.")
        return RemoteFileMetadata(
            etag=etag,
            name=str(payload.get("name") or "workbook.xlsx"),
            size=int(payload.get("size") or 0),
            last_modified=payload.get("lastModifiedDateTime"),
        )

    def download(self) -> RemoteFile:
        metadata = self.get_metadata()
        url = f"{self._item_url()}:/content"
        response = self._request("GET", url)
        if response.status_code >= 400:
            logger.error("SharePoint download failed with status %s", response.status_code)
            raise SharePointError("Unable to download SharePoint workbook.")
        content = response.content
        if not content.startswith(b"PK"):
            raise SharePointError("Downloaded content is not a valid Excel workbook.")
        logger.info(
            "Downloaded SharePoint file '%s' (%s bytes, etag=%s)",
            metadata.name,
            len(content),
            metadata.etag,
        )
        return RemoteFile(content=content, metadata=metadata)

    def ping(self) -> bool:
        try:
            self.get_metadata()
            return True
        except Exception:
            return False
