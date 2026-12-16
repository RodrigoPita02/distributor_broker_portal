"""FastAPI application entrypoint."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime
from io import BytesIO
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .config import settings
from .excel.repository import ExcelRepository
from .logging_setup import configure_logging
from .models import FilterRequest, HealthResponse, SearchRequest
from .services.data_source import DataSourceService, DataUnavailableError

configure_logging(settings)
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

repository = ExcelRepository()
data_source = DataSourceService(settings, repository=repository)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        await asyncio.to_thread(data_source.ensure_loaded, True)
        logger.info("Application startup completed. rows=%s", data_source.state.rows)
    except Exception:
        logger.warning("Startup data load failed; service will retry on demand.")
    yield


app = FastAPI(
    title=settings.app_title,
    docs_url="/api/docs" if settings.app_env != "production" else None,
    redoc_url=None,
    lifespan=lifespan,
)

if settings.allowed_hosts_list != ["*"]:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts_list)

if settings.cors_origins_list:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "An unexpected error occurred."})


@app.exception_handler(HTTPException)
async def custom_http_exception_handler(request: Request, exc: HTTPException):
    # Preserve FastAPI behaviour while ensuring detail is never a raw traceback.
    return await http_exception_handler(request, exc)


def _friendly_error(exc: Exception) -> str:
    if isinstance(exc, DataUnavailableError):
        return str(exc)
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
    if isinstance(exc, ValueError):
        return str(exc)
    return "Unable to complete the request."


async def _ensure_data(force: bool = False):
    return await asyncio.to_thread(data_source.ensure_loaded, force)


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse(
        request,
        "index.html",
        {"title": settings.app_title, "app_env": settings.app_env},
    )


@app.get("/api/health", response_model=HealthResponse)
async def health():
    payload = await asyncio.to_thread(data_source.health)
    status_code = 200 if payload["status"] in {"ok", "degraded"} else 503
    if status_code == 503:
        raise HTTPException(status_code=503, detail=payload.get("message") or "Unavailable")
    return payload


@app.post("/api/options")
async def options(body: FilterRequest):
    try:
        await _ensure_data()
        return await asyncio.to_thread(repository.options, body.filters)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=_friendly_error(exc)) from None


@app.post("/api/search")
async def search(body: SearchRequest):
    try:
        await _ensure_data()
        return await asyncio.to_thread(
            repository.search,
            body.filters,
            body.page,
            min(body.page_size, settings.max_page_size),
            body.sort_by,
            body.sort_dir,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=_friendly_error(exc)) from None


@app.post("/api/export")
async def export(body: FilterRequest):
    try:
        await _ensure_data()
        content = await asyncio.to_thread(repository.export, body.filters, settings.max_export_rows)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    except Exception as exc:
        raise HTTPException(status_code=500, detail=_friendly_error(exc)) from None

    filename = f"Distributor_Broker_Search_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
    # Keep Content-Disposition filename ASCII-safe.
    safe_name = filename.encode("ascii", "ignore").decode("ascii") or "export.xlsx"
    return StreamingResponse(
        BytesIO(content),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@app.post("/api/refresh")
async def refresh():
    try:
        state = await asyncio.to_thread(data_source.refresh)
        return {
            "status": "ok" if not state.stale else "degraded",
            "rows": state.rows,
            "columns": state.columns,
            "source_version": state.version,
            "last_loaded": state.loaded_at,
            "cache_stale": state.stale,
            "message": (
                "Source data refreshed."
                if not state.stale
                else "Refresh failed; continuing with the last valid cached workbook."
            ),
        }
    except Exception as exc:
        raise HTTPException(status_code=503, detail=_friendly_error(exc)) from None
