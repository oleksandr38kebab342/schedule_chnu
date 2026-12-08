#!/bin/sh
set -eu

echo "==> Checking configuration"
# У ENVIRONMENT=production відмовляємося стартувати з секретами за замовчуванням,
# ще до міграцій і створення суперадміністратора.
python -c "from app.core.config import settings, validate_production_settings as v; v(settings)"

echo "==> Waiting for the database"
python - <<'PY'
import sys
import time

from sqlalchemy import create_engine, text

from app.core.config import settings

for attempt in range(1, 61):
    try:
        engine = create_engine(settings.database_url, pool_pre_ping=True)
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        print("Database is ready")
        break
    except Exception as error:  # noqa: BLE001 — потрібен будь-який збій підключення
        print(f"Waiting for database ({attempt}/60): {error}")
        time.sleep(1)
else:
    sys.exit("Database is not reachable")
PY

echo "==> Applying migrations"
alembic upgrade head

echo "==> Syncing permissions and admin (demo data only if SEED_DEMO=1)"
python -m scripts.bootstrap

# nginx стоїть перед API в сусідньому контейнері, тому довіряємо X-Forwarded-* від нього.
echo "==> Starting API on :8000"
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 \
  --workers "${WEB_CONCURRENCY:-2}" \
  --proxy-headers --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-*}"
