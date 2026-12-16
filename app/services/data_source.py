"""Data source orchestration: local/UNC Excel and SharePoint-backed cache."""

from __future__ import annotations

import json
import logging
import shutil
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from threading import RLock
from typing import Any

from app.config import Settings
from app.excel.repository import ExcelRepository
from app.services.sharepoint import SharePointError, SharePointService

logger = logging.getLogger(__name__)


class DataUnavailableError(RuntimeError):
    """Raised when no valid workbook version is available."""


@dataclass
class CacheState:
    version: str | None = None
    source_path: str | None = None
    loaded_at: float | None = None
    last_success_at: float | None = None
    last_error: str | None = None
    stale: bool = False
    sharepoint_reachable: bool | None = None
    source_reachable: bool | None = None
    rows: int = 0
    columns: int = 0


def _friendly_source_error(exc: BaseException) -> str:
    if isinstance(exc, PermissionError):
        return (
            "Insufficient permissions to read the workbook. "
            "The account running the application needs read access to the file share."
        )
    if isinstance(exc, FileNotFoundError):
        return "Workbook source was not found."
    if isinstance(exc, OSError):
        return (
            "Workbook source is temporarily unavailable "
            "(network share may be offline or unreachable)."
        )
    return "Data is temporarily unavailable. Please try again later."


class DataSourceService:
    def __init__(
        self,
        settings: Settings,
        repository: ExcelRepository | None = None,
        sharepoint: SharePointService | None = None,
    ) -> None:
        self.settings = settings
        self.repository = repository or ExcelRepository()
        self.sharepoint = sharepoint
        self._lock = RLock()
        self.state = CacheState()
        self.settings.resolved_cache_dir.mkdir(parents=True, exist_ok=True)

    def _meta_path(self) -> Path:
        return self.settings.resolved_cache_dir / "cache_meta.json"

    def _cache_file_path(self) -> Path:
        return self.settings.resolved_cache_dir / "workbook_cache.xlsx"

    def _write_meta(self) -> None:
        payload = {
            "version": self.state.version,
            "source_path": self.state.source_path,
            "loaded_at": self.state.loaded_at,
            "last_success_at": self.state.last_success_at,
            "rows": self.state.rows,
            "columns": self.state.columns,
        }
        self._meta_path().write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def _load_workbook_file(self, path: Path, *, version: str, source_path: str) -> None:
        headers, rows = self.repository.load_from_path(path, self.settings.sheet_name)
        loaded_at = time.time()
        self.repository.replace_dataset(
            rows,
            headers,
            source_path=source_path,
            source_version=version,
            loaded_at=loaded_at,
        )
        self.state.version = version
        self.state.source_path = source_path
        self.state.loaded_at = loaded_at
        self.state.last_success_at = loaded_at
        self.state.last_error = None
        self.state.stale = False
        self.state.rows = len(rows)
        self.state.columns = len(headers)
        self._write_meta()

    def _atomic_write(self, target: Path, content: bytes) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(delete=False, dir=target.parent, suffix=".tmp") as handle:
            handle.write(content)
            temp_name = handle.name
        Path(temp_name).replace(target)

    def _atomic_copy(self, source: Path, target: Path) -> None:
        """Copy source to target via a temp file (read-only on the source)."""
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(delete=False, dir=target.parent, suffix=".tmp") as handle:
            temp_name = handle.name
        try:
            shutil.copyfile(source, temp_name)
            Path(temp_name).replace(target)
        except Exception:
            Path(temp_name).unlink(missing_ok=True)
            raise

    def _source_version(self, path: Path) -> str:
        stat = path.stat()
        return f"local:{stat.st_mtime_ns}:{stat.st_size}"

    def _recover_from_disk_cache(self, *, reason: str) -> CacheState | None:
        cache_file = self._cache_file_path()
        if self.repository.is_loaded:
            self.state.stale = True
            self.state.last_error = reason
            logger.warning("Serving in-memory workbook cache after source failure (%s).", reason)
            return self.state
        try:
            cache_available = cache_file.is_file()
        except OSError:
            cache_available = False
        if cache_available:
            try:
                version = self.state.version or f"cache:{cache_file.stat().st_mtime_ns}"
            except OSError:
                version = self.state.version or "cache:unknown"
            self._load_workbook_file(
                cache_file,
                version=version,
                source_path=str(self.settings.resolved_excel_path),
            )
            self.state.stale = True
            self.state.last_error = reason
            logger.info("Recovered workbook from on-disk cache after source failure (%s).", reason)
            return self.state
        return None

    def _ensure_sharepoint(self) -> SharePointService:
        if self.sharepoint is None:
            self.sharepoint = SharePointService(self.settings)
        return self.sharepoint

    def _needs_refresh(self, force: bool = False) -> bool:
        if force:
            return True
        if not self.repository.is_loaded or self.state.loaded_at is None:
            return True
        age = time.time() - self.state.loaded_at
        return age >= self.settings.cache_ttl_seconds

    def load_local(self, force: bool = False) -> CacheState:
        """Load workbook from EXCEL_PATH (UNC or local file) via a local read cache.

        The share file is never modified. openpyxl reads only the local cache copy
        so concurrent users do not repeatedly lock the network workbook.
        """
        with self._lock:
            path = self.settings.resolved_excel_path
            source_display = str(path)
            try:
                version = self._source_version(path)
                self.state.source_reachable = True
                if (
                    not force
                    and self.repository.is_loaded
                    and self.state.version == version
                    and not self._needs_refresh(False)
                ):
                    self.state.stale = False
                    return self.state

                cache_file = self._cache_file_path()
                need_copy = force or not cache_file.exists() or self.state.version != version
                if need_copy:
                    logger.info("Copying workbook to local cache from %s", source_display)
                    self._atomic_copy(path, cache_file)

                self._load_workbook_file(cache_file, version=version, source_path=source_display)
                self.state.sharepoint_reachable = None
                self.state.source_reachable = True
                logger.info("Local/UNC workbook loaded (%s rows) from cache.", self.state.rows)
                return self.state
            except (PermissionError, FileNotFoundError, OSError, ValueError) as exc:
                self.state.source_reachable = False
                self.state.last_error = type(exc).__name__
                logger.warning(
                    "Local/UNC workbook refresh failed (%s): %s",
                    type(exc).__name__,
                    source_display,
                )
                recovered = self._recover_from_disk_cache(reason=type(exc).__name__)
                if recovered is not None:
                    return recovered
                raise DataUnavailableError(_friendly_source_error(exc)) from None

    def load_sharepoint(self, force: bool = False) -> CacheState:
        with self._lock:
            sp = self._ensure_sharepoint()
            try:
                metadata = sp.get_metadata()
                self.state.sharepoint_reachable = True
                if (
                    not force
                    and self.repository.is_loaded
                    and self.state.version == metadata.etag
                    and not self._needs_refresh(False)
                ):
                    self.state.stale = False
                    return self.state

                remote = sp.download()
                cache_file = self._cache_file_path()
                # Validate before replacing in-memory / on-disk cache.
                temp_path = self.settings.resolved_cache_dir / "download_validate.xlsx"
                self._atomic_write(temp_path, remote.content)
                try:
                    headers, rows = self.repository.load_from_path(temp_path, self.settings.sheet_name)
                except Exception:
                    temp_path.unlink(missing_ok=True)
                    raise

                if not headers:
                    temp_path.unlink(missing_ok=True)
                    raise SharePointError("Downloaded workbook has no usable headers.")

                self._atomic_write(cache_file, remote.content)
                temp_path.unlink(missing_ok=True)
                loaded_at = time.time()
                self.repository.replace_dataset(
                    rows,
                    headers,
                    source_path=f"sharepoint:{self.settings.sharepoint_file_path}",
                    source_version=remote.metadata.etag,
                    loaded_at=loaded_at,
                )
                self.state.version = remote.metadata.etag
                self.state.source_path = f"sharepoint:{self.settings.sharepoint_file_path}"
                self.state.loaded_at = loaded_at
                self.state.last_success_at = loaded_at
                self.state.last_error = None
                self.state.stale = False
                self.state.rows = len(rows)
                self.state.columns = len(headers)
                self._write_meta()
                logger.info(
                    "SharePoint workbook refreshed (etag=%s, rows=%s).",
                    remote.metadata.etag,
                    self.state.rows,
                )
                return self.state
            except Exception as exc:
                self.state.sharepoint_reachable = False
                self.state.last_error = "source_unavailable"
                logger.warning("SharePoint refresh failed: %s", type(exc).__name__)
                if self.repository.is_loaded:
                    self.state.stale = True
                    return self.state
                # Attempt on-disk cache recovery.
                cache_file = self._cache_file_path()
                if cache_file.exists():
                    version = self.state.version or f"cache:{cache_file.stat().st_mtime_ns}"
                    self._load_workbook_file(
                        cache_file,
                        version=version,
                        source_path=str(cache_file),
                    )
                    self.state.stale = True
                    logger.info("Recovered workbook from local SharePoint cache.")
                    return self.state
                raise DataUnavailableError(
                    "Data is temporarily unavailable. Please try again later."
                ) from None

    def ensure_loaded(self, force: bool = False) -> CacheState:
        with self._lock:
            use_sharepoint = self.settings.data_source == "sharepoint" and self.settings.sharepoint_configured
            if use_sharepoint:
                if not force and self.repository.is_loaded and not self._needs_refresh(False):
                    return self.state
            else:
                if not force and self.repository.is_loaded and not self._needs_refresh(False):
                    path = self.settings.resolved_excel_path
                    try:
                        version = self._source_version(path)
                        if self.state.version == version:
                            self.state.source_reachable = True
                            return self.state
                    except OSError:
                        # Share unreachable — keep serving current in-memory data until TTL forces retry.
                        self.state.source_reachable = False
                        self.state.stale = True
                        return self.state

        if use_sharepoint:
            return self.load_sharepoint(force=force)
        return self.load_local(force=force)

    def refresh(self) -> CacheState:
        return self.ensure_loaded(force=True)

    def health(self) -> dict[str, Any]:
        try:
            self.ensure_loaded(force=False)
            status = "ok"
            message = None
            if self.state.stale:
                status = "degraded"
                message = "Serving cached data; source may be temporarily unavailable."
        except DataUnavailableError as exc:
            status = "unavailable"
            message = str(exc)
        except FileNotFoundError:
            status = "unavailable"
            message = "Workbook source was not found."
        except PermissionError:
            status = "unavailable"
            message = _friendly_source_error(PermissionError())
        except OSError:
            status = "unavailable"
            message = _friendly_source_error(OSError())
        except Exception:
            status = "unavailable"
            message = "Unable to load workbook data."

        return {
            "status": status,
            "app_env": self.settings.app_env,
            "data_source": self.settings.data_source,
            "sheet": self.settings.sheet_name,
            "rows": self.state.rows,
            "columns": self.state.columns,
            "source_path": self.state.source_path,
            "configured_excel_path": str(self.settings.resolved_excel_path),
            "source_version": self.state.version,
            "last_loaded": self.state.loaded_at,
            "last_success_at": self.state.last_success_at,
            "cache_stale": self.state.stale,
            "source_reachable": self.state.source_reachable,
            "sharepoint_configured": self.settings.sharepoint_configured,
            "sharepoint_reachable": self.state.sharepoint_reachable,
            "message": message,
        }
