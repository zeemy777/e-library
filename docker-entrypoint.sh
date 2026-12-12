#!/bin/sh
# Initialise schema + demo catalogue (idempotent), then serve.
set -e
cd /app/backend

PORT="${PORT:-5000}"

# Seed in the background so the web server binds $PORT immediately.
# Render's health check needs the port open; the seed can take a while on a
# free instance and may need to wait for an external MySQL service to wake up.
(
  attempt=1
  until python seed_library.py; do
    echo "Seed attempt ${attempt} failed; retrying in 10s..." >&2
    attempt=$((attempt + 1))
    sleep 10
  done
  echo "Seed completed."
) &

exec gunicorn \
  --bind "0.0.0.0:${PORT}" \
  --workers "${WEB_CONCURRENCY:-2}" \
  --threads "${GUNICORN_THREADS:-4}" \
  --timeout "${GUNICORN_TIMEOUT:-120}" \
  run:app
