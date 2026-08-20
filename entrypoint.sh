#!/bin/sh
set -e

echo "[entrypoint] Alembic migration'lari uygulaniyor..."
alembic upgrade head

echo "[entrypoint] API baslatiliyor..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
