#!/bin/sh
# Initialise schema + demo catalogue (idempotent), then serve.
set -e
cd /app/backend

PORT="${PORT:-5000}"

# The app can also auto-seed on start; disable that here so the entrypoint is
# the single seeder and we don't run concurrent seed processes.
export AUTO_SEED_ON_START=false

# Seed in the background so the web server binds $PORT immediately.
# Render's health check needs the port open; the seed can take a while on a
# free instance and may need to wait for an external MySQL service to wake up.
(
  attempt=1
  until python seed_library.py; do
    echo "Seed attempt ${attempt} failed; retrying in 15s..." >&2
    attempt=$((attempt + 1))
    sleep 15
  done
  echo "Seed completed."
) &

exec gunicorn \
  --bind "0.0.0.0:${PORT}" \
  --workers "${WEB_CONCURRENCY:-2}" \
  --threads "${GUNICORN_THREADS:-4}" \
  --timeout "${GUNICORN_TIMEOUT:-120}" \
  run:app
