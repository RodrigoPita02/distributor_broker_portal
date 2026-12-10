from datetime import datetime
from io import BytesIO
from typing import Any
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from .config import settings
from .excel_service import ExcelRepository

app = FastAPI(title=settings.app_title, docs_url="/api/docs")
app.mount("/static", StaticFiles(directory=str(__import__('pathlib').Path(__file__).parent/'static')), name="static")
templates = Jinja2Templates(directory=str(__import__('pathlib').Path(__file__).parent/'templates'))
repo = ExcelRepository(settings.resolved_excel_path, settings.sheet_name, settings.cache_seconds)

class SearchRequest(BaseModel):
    filters: dict[str, Any] = Field(default_factory=dict)
    page: int = Field(1, ge=1)
    page_size: int = Field(50, ge=10, le=200)
    sort_by: str = "Date of Request"
    sort_dir: str = "desc"
    all_rows: bool = False

class FilterRequest(BaseModel): filters: dict[str, Any] = Field(default_factory=dict)

@app.get("/", response_class=HTMLResponse)
def home(request: Request): return templates.TemplateResponse("index.html", {"request": request, "title": settings.app_title})

@app.get("/api/health")
def health():
    try:
        repo.load()
        return {"status":"ok","sheet":settings.sheet_name,"rows":len(repo.rows),"source_path":str(settings.resolved_excel_path),"source_modified":repo._mtime,"last_loaded":repo._loaded_at}
    except Exception as e: raise HTTPException(503, str(e))

@app.post("/api/options")
def options(body: FilterRequest):
    try: return repo.options(body.filters)
    except Exception as e: raise HTTPException(500, str(e))

@app.post("/api/search")
def search(body: SearchRequest):
    try: return repo.search(body.filters, body.page, body.page_size, body.sort_by, body.sort_dir, body.all_rows)
    except Exception as e: raise HTTPException(500, str(e))

@app.post("/api/export")
def export(body: FilterRequest):
    try: content = repo.export(body.filters, settings.max_export_rows)
    except ValueError as e: raise HTTPException(400, str(e))
    except Exception as e: raise HTTPException(500, str(e))
    name=f"Distributor_Broker_Search_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
    return StreamingResponse(BytesIO(content), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition":f'attachment; filename="{name}"'})

@app.post("/api/refresh")
def refresh():
    try: repo.load(force=True); return {"status":"ok","rows":len(repo.rows)}
    except Exception as e: raise HTTPException(500, str(e))
