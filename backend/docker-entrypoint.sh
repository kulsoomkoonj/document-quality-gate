#!/bin/sh
set -eu

python - <<'PY'
import os, time
import psycopg

url = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
for attempt in range(30):
    try:
        with psycopg.connect(url) as conn:
            conn.execute("SELECT 1")
        break
    except Exception:
        time.sleep(1)
else:
    raise SystemExit("database did not become ready")
PY

if [ "${1:-api}" = "api" ]; then
  alembic upgrade head
  exec uvicorn app.main:app --host 0.0.0.0 --port 8000
fi

if [ "${1:-}" = "worker" ]; then
  exec python -m app.worker
fi

exec "$@"
