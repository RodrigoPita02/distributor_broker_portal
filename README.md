# Distributor & Broker Portal

Internal Visteon supply-chain portal for searching and exporting **Distributor / Broker** purchasing request data without editing the source workbook.

## 1. Description

The application loads a controlled Excel worksheet from a network UNC path (or optional SharePoint via Microsoft Graph), exposes searchable filters in a web UI, and exports filtered results to a validated `.xlsx` file.

Primary users: Open Market Quotation / Supply Chain teams.

## 2. Architecture

```
Browser (Edge / Chrome)
        │
        ▼
IIS (ARR reverse proxy, HTTPS)          ← production only
        │
        ▼
Uvicorn ASGI (Windows service / local)  ← FastAPI cannot run inside IIS worker
        │
        ▼
FastAPI (app/main.py)
        │
        ├── ExcelRepository (filters, search, pagination, export)
        └── DataSourceService
                ├── UNC / local workbook → atomic copy into data/cache → openpyxl
                └── SharePointService + GraphAuthService (optional)
```

**Why Uvicorn remains:** FastAPI is ASGI. IIS does not host ASGI natively. Production uses IIS as a reverse proxy in front of a Windows service that runs Uvicorn on `127.0.0.1`.

Heavy Excel I/O runs in worker threads (`asyncio.to_thread`) so the event loop is not blocked. Concurrent users share one in-memory dataset refreshed from a **local cache copy** of the UNC file (read-only on the share).

## 3. Directory structure

```
app/
  main.py                 # HTTP API + UI entrypoint
  config.py               # Environment settings (UNC path centralised here)
  models.py               # Pydantic request models
  logging_setup.py        # Rotating file + console logging
  excel/
    columns.py            # Column contracts
    normalize.py          # Value sanitisation
    repository.py         # Search / filter engine
    export.py             # Excel export + integrity checks
  services/
    graph_auth.py         # Entra ID / Managed Identity tokens (optional)
    sharepoint.py         # Graph file metadata + download (optional)
    data_source.py        # UNC/local cache orchestration
  templates/index.html
  static/app.js
  static/styles.css
data/
  Distributor_Broker_to_buy.xlsx   # Offline / test fixture only
  cache/                           # Runtime workbook cache (writable)
deploy/iis/
  web.config              # IIS ARR reverse-proxy rules
  install-service.ps1     # NSSM Windows service install
  uninstall-service.ps1
  IIS-SETUP.md            # Full IIS / permissions procedure
logs/
tests/
```

## 4. Requirements

- Python 3.11+ recommended (3.10+ supported)
- Network access to `\\pavpd086\S3C\` when using the production UNC path
- Microsoft Edge or Google Chrome for the UI
- Production host: IIS + ARR + URL Rewrite + NSSM (see `deploy/iis/IIS-SETUP.md`)

## 5. Installation (developer machine)

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux/macOS
source .venv/bin/activate

pip install -r requirements.txt
copy .env.example .env   # Windows
# cp .env.example .env   # Linux/macOS
```

Default `EXCEL_PATH` is the UNC share. If that path is not reachable on your PC, override in `.env`:

```
EXCEL_PATH=data/Distributor_Broker_to_buy.xlsx
```

## 6. Configuration

See `.env.example`. Important variables:

| Variable | Purpose |
|----------|---------|
| `APP_ENV` | `development` / `uat` / `production` |
| `DATA_SOURCE` | `local` (UNC/file) or `sharepoint` |
| `EXCEL_PATH` | **UNC** workbook path (no mapped drives) |
| `SHEET_NAME` | Worksheet name (`Distributor_Broker to buy`) |
| `CACHE_TTL_SECONDS` | In-memory freshness window |
| `CACHE_DIR` | Local cache directory |
| `MAX_EXPORT_ROWS` | Export safety limit |
| `HOST` / `PORT` | Uvicorn bind (use `127.0.0.1` behind IIS) |
| `ALLOWED_HOSTS` | Public hostname(s) in production |
| `GRAPH_*` / `SHAREPOINT_*` | Optional Microsoft Graph integration |

Never commit secrets. `.env` is gitignored.

### Production Excel source

```
EXCEL_PATH=\\pavpd086\S3C\Distributor_Broker to buy.xlsx
SHEET_NAME=Distributor_Broker to buy
DATA_SOURCE=local
```

The application copies the file into `data/cache` before parsing. It never modifies the share workbook.

## 7. Local execution

**Recommended on a new Windows PC:**

```bat
setup_and_run.bat
```

If the UNC path is unreachable, set `EXCEL_PATH=data/Distributor_Broker_to_buy.xlsx` in `.env` first.

Alternative:

```bash
# Windows
run.bat

python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`.

## 8. Production on Windows Server / IIS

Full procedure: **[`deploy/iis/IIS-SETUP.md`](deploy/iis/IIS-SETUP.md)**.

Summary:

1. Deploy code, create `.venv`, install `requirements.txt`, configure `.env`.
2. Install Windows service with `deploy/iis/install-service.ps1` (NSSM → Uvicorn on localhost).
3. Configure IIS site with `deploy/iis/web.config` (ARR reverse proxy).
4. Grant the **service account** read access to the UNC share and write access to `logs\` / `data\cache\`.

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 --proxy-headers
```

API docs are disabled in production (`/api/docs` hidden).

### Access control note

This release does **not** implement application-level authentication. Access must be controlled by Visteon infrastructure (private network, SSO gateway, reverse-proxy auth, or equivalent).

## 9. Tests

```bash
pytest -q
```

SharePoint tests are mocked. Tests force the local fixture workbook under `data/`.

### Validated in this repository environment

- Unit/API/filter/export/concurrency tests via pytest
- Local cache copy + recovery when the source file is missing / permission denied (mocked)

### Requires real IIS / Visteon network (IT)

- UNC access from the IIS host to `\\pavpd086\S3C\`
- Service-account share + NTFS ACLs
- ARR proxy + TLS hostname
- Auto-start after server reboot
- Multi-user load against the live share

## 10. SharePoint / Entra ID (optional)

SharePoint mode remains available when `DATA_SOURCE=sharepoint` and Graph variables are provided by IT. The current production path is the **UNC file share**, not SharePoint.

## 11. Logging

- Console + rotating files in `logs/app.log` and `logs/error.log`
- Service stdout/stderr (NSSM): `logs/service-stdout.log`, `logs/service-stderr.log`
- Levels via `LOG_LEVEL`
- UNC / permission failures are logged without secrets

## 12. Troubleshooting

| Symptom | Likely cause | Action |
|---------|--------------|--------|
| Health 503 / data unavailable | UNC missing or ACLs | Check `EXCEL_PATH` and service account read rights |
| Status degraded | Share unreachable | App serves last valid cache; restore network / ACLs |
| Permission errors only under IIS | Service account ≠ developer account | Grant read on `\\pavpd086\S3C\` to the service identity |
| Export 400 | Zero rows or over limit | Adjust filters / `MAX_EXPORT_ROWS` |
| IIS 502 | Uvicorn service down | Start `DistributorBrokerPortal`; check `logs\service-stderr.log` |
| Dropdowns empty | Source not loaded | Check `/api/health` and Refresh |

## 13. Rollback

1. Stop the Windows service (and/or IIS site).
2. Redeploy the previous release artifact/commit.
3. Restore the previous `.env` if configuration changed.
4. Keep `data/cache/workbook_cache.xlsx` if it is still valid.
5. Start the service and verify `/api/health`.

## 14. Security

- No secrets in repository or logs
- Security headers: `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`
- Input validation via Pydantic
- HTML escaping in the UI
- Configurable CORS / trusted hosts
- Export row limits
- Workbook access is **read-only**; portal never writes the source Excel
- Service account should have least privilege (read share, write local cache/logs only)

## 15. IT pending items

These cannot be completed from a developer workstation alone:

1. Confirm service account + read ACL on `\\pavpd086\S3C\Distributor_Broker to buy.xlsx`
2. Install/enable IIS ARR + URL Rewrite on the target server
3. Set production `ALLOWED_HOSTS` to the real public hostname(s)
4. Install NSSM and run `deploy/iis/install-service.ps1` elevated
5. Bind TLS certificate and validate end-to-end through IIS
6. Verify auto-start after reboot

## 16. Known limitations

- No interactive user authentication inside the app (infra-dependent)
- Workbook is read-only; other Excel sheets are not exposed
- Live UNC / IIS validation depends on Visteon network and IT grants
