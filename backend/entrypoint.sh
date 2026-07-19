#!/usr/bin/env bash
# =============================================================================
# Backend container entrypoint.
# Runs Alembic migrations before starting the main process.
# Celery workers (identified by first arg == "celery") skip migrations.
# =============================================================================
set -euo pipefail

echo "==> Entrypoint: args=$*"

if [[ "${1:-}" != "celery" ]]; then
  echo "==> Running Alembic migrations..."
  alembic upgrade head
  echo "==> Seeding default admin user..."
  python -m scripts.seed_admin || true
  echo "==> Migrations complete."
else
  echo "==> Celery worker detected — skipping migrations."
fi

if [[ "${1:-}" == "uvicorn" ]] && [[ -n "${PORT:-}" ]]; then
  echo "==> Production environment detected: binding uvicorn to PORT=${PORT}"
  exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT}"
fi

exec "$@"

