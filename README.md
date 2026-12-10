# Distributor & Broker Portal

Internal Visteon supply-chain portal for searching and exporting **Distributor / Broker** purchasing request data without editing the source workbook.

## 1. Description

The application loads a controlled Excel worksheet (locally or from SharePoint via Microsoft Graph), exposes searchable filters in a web UI, and exports filtered results to a validated `.xlsx` file.

Primary users: Open Market Quotation / Supply Chain teams.

## 2. Architecture

```
Browser (Edge / Chrome)
        │
        ▼
FastAPI (app/main.py)
        │
        ├── ExcelRepository (filters, search, pagination, export)
        └── DataSourceService
                ├── local workbook (development / fallback)
                └── SharePointService + GraphAuthService (production)
                        └── atomic file cache (data/cache)
```

Heavy Excel I/O runs in worker threads (`asyncio.to_thread`) so the event loop is not blocked.

## 3. Directory structure

```
app/
  main.py                 # HTTP API + UI entrypoint
  config.py               # Environment settings
  models.py               # Pydantic request models
  logging_setup.py        # Rotating file + console logging
  excel/
    columns.py            # Column contracts
    normalize.py          # Value sanitisation
    repository.py         # Search / filter engine
    export.py             # Excel export + integrity checks
  services/
    graph_auth.py         # Entra ID / Managed Identity tokens
    sharepoint.py         # Graph file metadata + download
    data_source.py        # Cache orchestration
  templates/index.html
  static/app.js
  static/styles.css
data/
  Distributor_Broker_to_buy.xlsx
  cache/                  # SharePoint/local cache artifacts
logs/
tests/
```

## 4. Requirements

- Python 3.11+ recommended (3.10+ supported)
- Network access to Microsoft Graph when `DATA_SOURCE=sharepoint`
- Microsoft Edge or Google Chrome for the UI

## 5. Installation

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

Place a workbook at `data/Distributor_Broker_to_buy.xlsx` for local mode, or configure SharePoint variables.

## 6. Configuration

See `.env.example`. Important variables:

| Variable | Purpose |
|----------|---------|
| `APP_ENV` | `development` / `uat` / `production` |
| `DATA_SOURCE` | `local` or `sharepoint` |
| `EXCEL_PATH` | Relative/local workbook path |
| `SHEET_NAME` | Worksheet name |
| `CACHE_TTL_SECONDS` | Cache freshness window |
| `MAX_EXPORT_ROWS` | Export safety limit |
| `GRAPH_*` / `SHAREPOINT_*` | Microsoft Graph integration |

Never commit secrets. `.env` is gitignored.

## 7. Local execution

**Recommended on a new Windows PC** (creates venv, installs deps, creates `.env`, starts the app):

```bat
setup_and_run.bat
```

Double-click the file or run it from PowerShell/CMD in the project folder.

Alternative shortcuts:

```bash
# Windows
run.bat

# Linux/macOS
chmod +x run.sh && ./run.sh
```

Or:

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`.

## 8. Tests

```bash
pytest -q
```

SharePoint tests are mocked. Real Graph integration tests require IT credentials and are not part of the default suite.

## 9. SharePoint / Entra ID setup (IT)

### App registration

1. Create an App Registration in Microsoft Entra ID.
2. Prefer **application permissions** with least privilege, ideally limited to the specific SharePoint site.
3. Suggested permission options (IT to confirm the least-privilege choice approved for Visteon):
   - Site-scoped access via Sites.Selected + grant to the target site, **or**
   - `Files.Read.All` / `Sites.Read.All` if site-scoped grants are not available yet.
4. Admin consent is typically required for application permissions.
5. Create a client secret **or** configure Managed Identity on the hosting resource and set `GRAPH_USE_MANAGED_IDENTITY=true`.

### Values IT must provide

- Tenant ID → `GRAPH_TENANT_ID`
- Application (client) ID → `GRAPH_CLIENT_ID`
- Client secret → `GRAPH_CLIENT_SECRET` (unless Managed Identity)
- SharePoint site ID → `SHAREPOINT_SITE_ID`
- Optional drive ID → `SHAREPOINT_DRIVE_ID`
- File path inside the library → `SHAREPOINT_FILE_PATH`  
  Example: `Shared Documents/Open Market Quotation/Distributor_Broker to buy.xlsx`

### Application settings for SharePoint mode

```
DATA_SOURCE=sharepoint
GRAPH_TENANT_ID=...
GRAPH_CLIENT_ID=...
GRAPH_CLIENT_SECRET=...
SHAREPOINT_SITE_ID=...
SHAREPOINT_FILE_PATH=...
```

### Connectivity test

1. Set the variables above in UAT.
2. Start the app and open `/api/health`.
3. Confirm `sharepoint_configured=true` and `status` is `ok` or `degraded`.
4. Use **Refresh** in the UI and confirm `source_version` (ETag) changes when the file changes.

Tokens/secrets are never written to logs.

## 10. UAT deployment

1. Deploy code to the UAT host (Windows or Linux).
2. Create a virtualenv and install `requirements.txt`.
3. Configure `.env` with `APP_ENV=uat` and SharePoint credentials from IT.
4. Run:

```bash
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers
```

5. Restrict network access via firewall / reverse proxy.
6. Validate health, search, pagination, export, and refresh.

## 11. Production deployment

1. Set `APP_ENV=production`.
2. Do **not** use `--reload`.
3. Prefer a reverse proxy (IIS ARR / nginx / corporate gateway) terminating TLS.
4. Bind to an internal interface or localhost behind the proxy.
5. Set `ALLOWED_HOSTS` to the real hostname(s).
6. Configure `DATA_SOURCE=sharepoint` with Managed Identity when available.
7. Ensure `data/cache` and `logs` are writable by the service account.
8. Example:

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 --proxy-headers
```

API docs are disabled in production (`/api/docs` hidden).

### Access control note

This release does **not** implement application-level authentication. Access must be controlled by Visteon infrastructure (private network, SSO gateway, reverse-proxy auth, or equivalent).

## 12. Logging

- Console + rotating files in `logs/app.log` and `logs/error.log`
- Levels via `LOG_LEVEL`
- Refresh, cache recovery, and integration failures are logged without secrets

## 13. Troubleshooting

| Symptom | Likely cause | Action |
|---------|--------------|--------|
| Health 503 / data unavailable | Missing workbook or SharePoint misconfig | Check `EXCEL_PATH` or Graph variables |
| Status degraded | SharePoint unreachable | App serves last valid cache; restore Graph access |
| Export 400 | Zero rows or over limit | Adjust filters / `MAX_EXPORT_ROWS` |
| Repair prompt in Excel | Should not occur after export rewrite | Capture file and open issue with sample filters |
| Dropdowns empty | Source not loaded | Check `/api/health` and Refresh |

## 14. Rollback

1. Stop the service.
2. Redeploy the previous release artifact/commit.
3. Restore the previous `.env` if configuration changed.
4. Keep `data/cache/workbook_cache.xlsx` if it is still valid.
5. Start the service and verify `/api/health`.

## 15. Security

- No secrets in repository or logs
- Security headers: `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`
- Input validation via Pydantic
- HTML escaping in the UI
- Configurable CORS / trusted hosts
- Export row limits
- SharePoint permissions should be least privilege

## 16. Known limitations

- No interactive user authentication inside the app (infra-dependent)
- Workbook is read-only; other Excel sheets are not exposed yet
- Real SharePoint connectivity depends on IT-provided Entra ID app + grants
- Microsoft Excel desktop repair-free opening is validated via openpyxl/ZIP checks plus structural rules; final visual confirmation on corporate Excel builds is still recommended in UAT
