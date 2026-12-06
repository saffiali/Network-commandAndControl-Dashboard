#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORT="${PORT:-8000}"

if [[ ! -f "$ROOT_DIR/.env" && -f "$ROOT_DIR/.env.example" ]]; then
  cp "$ROOT_DIR/.env.example" "$ROOT_DIR/.env"
fi

if [[ ! -d "$ROOT_DIR/frontend/dist" ]]; then
  echo "[PiDashboard] Building frontend bundle..."
  (cd "$ROOT_DIR/frontend" && npm install && npm run build)
fi

if [[ ! -x "$ROOT_DIR/backend/.venv/bin/uvicorn" ]]; then
  echo "[PiDashboard] Provisioning Python virtual environment..."
  (cd "$ROOT_DIR/backend" && uv venv .venv && uv pip install --python .venv/bin/python -e .)
fi

echo "[PiDashboard] Starting at http://localhost:${PORT}"
exec "$ROOT_DIR/backend/.venv/bin/uvicorn" app.main:app \
  --app-dir "$ROOT_DIR/backend" \
  --host 0.0.0.0 \
  --port "$PORT"
