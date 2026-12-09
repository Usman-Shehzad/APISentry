#!/bin/sh
# Apply pending migrations, then start the API. Running this on every container start is safe:
# Alembic is idempotent and this is what the README asks you to run by hand in non-Docker setups.
set -e

alembic upgrade head
exec uvicorn app.main:app --host 0.0.0.0 --port 7001
