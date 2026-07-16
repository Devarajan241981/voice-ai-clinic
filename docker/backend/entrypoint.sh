#!/usr/bin/env bash
# Shared entrypoint for backend/worker/beat containers: waits for Postgres,
# applies migrations exactly once (guarded by a Postgres advisory lock so
# concurrently-starting containers don't race each other), collects static
# files in production, then execs whatever CMD the image/service defines.
set -euo pipefail

echo "[entrypoint] waiting for postgres at ${POSTGRES_HOST}:${POSTGRES_PORT}..."
until python -c "
import os, sys, psycopg
try:
    psycopg.connect(
        host=os.environ['POSTGRES_HOST'],
        port=os.environ['POSTGRES_PORT'],
        dbname=os.environ['POSTGRES_DB'],
        user=os.environ['POSTGRES_USER'],
        password=os.environ['POSTGRES_PASSWORD'],
        connect_timeout=3,
    ).close()
except Exception as exc:
    print(exc, file=sys.stderr)
    sys.exit(1)
"; do
  sleep 1
done
echo "[entrypoint] postgres is reachable."

if [ "${RUN_MIGRATIONS_ON_BOOT:-true}" = "true" ]; then
  echo "[entrypoint] acquiring migration lock..."
  python -c "
import os
import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', os.environ.get('DJANGO_SETTINGS_MODULE', 'config.settings.prod'))
django.setup()
from django.db import connection
with connection.cursor() as cursor:
    cursor.execute('SELECT pg_advisory_lock(727271)')
    from django.core.management import call_command
    call_command('migrate', '--noinput')
    cursor.execute('SELECT pg_advisory_unlock(727271)')
"
  echo "[entrypoint] migrations applied."
fi

if [ "${DJANGO_SETTINGS_MODULE:-}" = "config.settings.prod" ] && [ "${RUN_COLLECTSTATIC_ON_BOOT:-true}" = "true" ]; then
  echo "[entrypoint] collecting static files..."
  python manage.py collectstatic --noinput
fi

exec "$@"
