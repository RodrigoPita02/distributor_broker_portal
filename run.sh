#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d .venv ]; then
  python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
pip install -r requirements.txt

if [ ! -f .env ]; then
  cp .env.example .env
fi

set -a
# shellcheck disable=SC1091
source .env
set +a

HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8000}"
APP_ENV="${APP_ENV:-development}"

if [ "$APP_ENV" = "production" ]; then
  echo "Starting production server on ${HOST}:${PORT}"
  exec python -m uvicorn app.main:app --host "$HOST" --port "$PORT" --workers 1 --proxy-headers
else
  echo "Starting development server on ${HOST}:${PORT}"
  exec python -m uvicorn app.main:app --host "$HOST" --port "$PORT"
fi
