#!/usr/bin/env bash
set -euo pipefail

# only the api service sets this - avoids every replica/service racing
# to run migrations on startup
if [ "${RUN_MIGRATIONS:-0}" = "1" ]; then
    alembic upgrade head
fi

exec "$@"
