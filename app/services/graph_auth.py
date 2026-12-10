"""Microsoft Graph authentication (client credentials / managed identity)."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

import httpx

from app.config import Settings

logger = logging.getLogger(__name__)


class GraphAuthError(RuntimeError):
    """Raised when Graph authentication fails."""


@dataclass
class AccessToken:
    token: str
    expires_at: float

    @property
    def is_valid(self) -> bool:
        return time.time() < (self.expires_at - 60)


class GraphAuthService:
    def __init__(self, settings: Settings, client: httpx.Client | None = None) -> None:
        self.settings = settings
        self._client = client
        self._owns_client = client is None
        self._token: AccessToken | None = None

    def _http(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(timeout=self.settings.graph_timeout_seconds)
        return self._client

    def close(self) -> None:
        if self._owns_client and self._client is not None:
            self._client.close()
            self._client = None

    def get_token(self) -> str:
        if self._token and self._token.is_valid:
            return self._token.token

        if self.settings.graph_use_managed_identity:
            token = self._token_from_managed_identity()
        else:
            token = self._token_from_client_credentials()
        self._token = token
        return token.token

    def _token_from_client_credentials(self) -> AccessToken:
        tenant = self.settings.graph_tenant_id
        client_id = self.settings.graph_client_id
        secret = self.settings.graph_client_secret
        if not tenant or not client_id or not secret:
            raise GraphAuthError("Graph client credentials are not configured.")

        url = f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token"
        data = {
            "client_id": client_id,
            "client_secret": secret,
            "scope": "https://graph.microsoft.com/.default",
            "grant_type": "client_credentials",
        }
        response = self._http().post(url, data=data)
        if response.status_code >= 400:
            logger.error("Graph token request failed with status %s", response.status_code)
            raise GraphAuthError("Unable to authenticate with Microsoft Graph.")
        payload = response.json()
        expires_in = int(payload.get("expires_in", 3600))
        return AccessToken(token=payload["access_token"], expires_at=time.time() + expires_in)

    def _token_from_managed_identity(self) -> AccessToken:
        # Azure Instance Metadata / App Service managed identity endpoint.
        url = "http://169.254.169.254/metadata/identity/oauth2/token"
        params = {
            "api-version": "2019-08-01",
            "resource": "https://graph.microsoft.com/",
        }
        headers = {"Metadata": "true"}
        response = self._http().get(url, params=params, headers=headers)
        if response.status_code >= 400:
            logger.error("Managed identity token request failed with status %s", response.status_code)
            raise GraphAuthError("Unable to authenticate via Managed Identity.")
        payload = response.json()
        expires_on = float(payload.get("expires_on", time.time() + 3600))
        return AccessToken(token=payload["access_token"], expires_at=expires_on)
