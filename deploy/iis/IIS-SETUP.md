# IIS + Windows Service setup (Distributor & Broker Portal)

## Architecture decision

The portal is a **FastAPI (ASGI)** application. IIS does **not** replace Uvicorn.

| Layer | Role |
|-------|------|
| IIS + ARR + URL Rewrite | Public HTTPS endpoint, reverse proxy |
| Windows Service (NSSM) | Auto-starts Uvicorn on `127.0.0.1:8000` |
| FastAPI / Uvicorn | Application logic |
| UNC share | Read-only Excel source (`\\pavpd086\S3C\...`) |
| `data/cache` | Local copy of the workbook (avoids locking the share) |

Do **not** use mapped drive letters. Do **not** assume the developer’s interactive login permissions apply to the service account.

## Prerequisites (IT)

1. Windows Server with IIS
2. [URL Rewrite](https://www.iis.net/downloads/microsoft/url-rewrite) module
3. [Application Request Routing (ARR)](https://www.iis.net/downloads/microsoft/application-request-routing) with **proxy enabled**
4. Python 3.11+ on the server
5. [NSSM](https://nssm.cc/) available to the admin installing the service
6. A **service account** (domain preferred) with:
   - **Read** on `\\pavpd086\S3C\` and on `Distributor_Broker to buy.xlsx`
   - **Modify** on the app folders `logs\` and `data\cache\`
   - **Log on as a service** right

## 1. Deploy application files

1. Copy the project to a server path (example only — use the path IT assigns), e.g. `D:\apps\distributor_broker_portal`.
2. Create the virtualenv and install dependencies:

```bat
cd /d D:\apps\distributor_broker_portal
python -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\pip.exe install -r requirements.txt
```

3. Copy `.env.example` to `.env` and set at least:

```
APP_ENV=production
HOST=127.0.0.1
PORT=8000
DATA_SOURCE=local
EXCEL_PATH=\\pavpd086\S3C\Distributor_Broker to buy.xlsx
SHEET_NAME=Distributor_Broker to buy
ALLOWED_HOSTS=<iis-public-hostname>
```

Replace `<iis-public-hostname>` with the real hostname(s) users will open. Do not leave `*` in production if IT policy forbids it.

4. Ensure folders exist and are writable by the service account:

- `logs\`
- `data\cache\`

## 2. Install the Windows service

From an **elevated** PowerShell:

```powershell
cd D:\apps\distributor_broker_portal\deploy\iis
.\install-service.ps1 -ProjectRoot "D:\apps\distributor_broker_portal" -ServiceAccount "DOMAIN\svc_broker_portal"
```

Validate locally on the server (bypassing IIS):

```powershell
Invoke-WebRequest http://127.0.0.1:8000/api/health
```

Expect HTTP 200 with `"status": "ok"` or `"degraded"`.

To remove the service later:

```powershell
.\uninstall-service.ps1
```

## 3. Configure IIS site

1. Create an IIS site (or application) whose physical path contains `deploy\iis\web.config` (or copy `web.config` into the site root).
2. Bind the corporate hostname / HTTPS certificate per IT standards.
3. In ARR: enable proxy (`Application Request Routing Cache` → Server Proxy Settings → Enable proxy).
4. Allow reverse-proxy server variables if using `HTTP_X_FORWARDED_*` (IIS Manager → URL Rewrite → View Server Variables).
5. Confirm requests to the public URL reach Uvicorn (home page and `/api/health`).

## 4. Permissions checklist (UNC)

| Resource | Permission | Identity |
|----------|------------|----------|
| `\\pavpd086\S3C\` (share + NTFS) | Read | Service account running `DistributorBrokerPortal` |
| `Distributor_Broker to buy.xlsx` | Read | Same |
| App `logs\` | Modify | Same |
| App `data\cache\` | Modify | Same |

The portal never writes to the Excel workbook. Exports are generated in memory and downloaded by the browser.

If health returns permission errors, fix the **service account** grants — fixing only the installing admin’s personal access is not enough.

## 5. Operations

| Task | Action |
|------|--------|
| Start / stop | `services.msc` → `DistributorBrokerPortal`, or `nssm start/stop DistributorBrokerPortal` |
| App logs | `logs\app.log`, `logs\error.log` |
| Service stdout/stderr | `logs\service-stdout.log`, `logs\service-stderr.log` |
| Force data reload | UI Refresh, or `POST /api/refresh` |
| After reboot | Service is `SERVICE_AUTO_START`; confirm IIS site is started |

## 6. Rollback

1. Stop `DistributorBrokerPortal`.
2. Restore the previous application folder / `.env`.
3. Reinstall or restart the service.
4. Verify `/api/health`.

## 7. What this environment cannot validate

The following require the real Windows Server / Visteon network:

- UNC reachability from the IIS host to `\\pavpd086\S3C\`
- Service-account NTFS/share ACLs
- ARR + TLS bindings for the corporate hostname
- Behaviour after a full server reboot under the service account
