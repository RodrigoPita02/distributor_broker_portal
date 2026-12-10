@echo off
cd /d %~dp0
if not exist .venv (
  python -m venv .venv
)
call .venv\Scripts\activate
python -m pip install -r requirements.txt
if not exist .env (
  copy .env.example .env
)
set /p PORT_FROM_ENV=<.env 2>nul
for /f "tokens=2 delims==" %%A in ('findstr /B /C:"PORT=" .env') do set PORT=%%A
if "%PORT%"=="" set PORT=8000
for /f "tokens=2 delims==" %%A in ('findstr /B /C:"HOST=" .env') do set HOST=%%A
if "%HOST%"=="" set HOST=127.0.0.1
for /f "tokens=2 delims==" %%A in ('findstr /B /C:"APP_ENV=" .env') do set APP_ENV=%%A
if /I "%APP_ENV%"=="production" (
  echo Starting production server on %HOST%:%PORT%
  python -m uvicorn app.main:app --host %HOST% --port %PORT% --workers 1 --proxy-headers
) else (
  echo Starting development server on %HOST%:%PORT%
  start http://%HOST%:%PORT%
  python -m uvicorn app.main:app --host %HOST% --port %PORT%
)
