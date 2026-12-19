#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export APP_ENV=development

echo "Starting IPLoom Backend (http://localhost:8000) and UI (http://localhost:5173)..."

(cd "$ROOT_DIR/backend" && python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload --reload-dir app) &
BACKEND_PID=$!

cleanup() {
  echo "Stopping backend..."
  kill "$BACKEND_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

cd "$ROOT_DIR/ui"
npm run dev
