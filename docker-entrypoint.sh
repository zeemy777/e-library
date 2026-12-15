#!/bin/sh
# Serve the API. Seeding is handled by the app on startup (AUTO_SEED_ON_START)
# so status is visible via /api/seed-status and we avoid concurrent seeders.
set -e
cd /app/backend

PORT="${PORT:-5000}"

exec gunicorn \
  --bind "0.0.0.0:${PORT}" \
  --workers "${WEB_CONCURRENCY:-2}" \
  --threads "${GUNICORN_THREADS:-4}" \
  --timeout "${GUNICORN_TIMEOUT:-120}" \
  run:app
