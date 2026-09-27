#!/usr/bin/env bash
# Backend unit + integration tests. Frontend has no tests by design (see AGENTS.md).
# Usage: scripts/test.sh [pytest args...]
#   - Uses TEST_MONGO_URI if set (CI), otherwise starts a disposable MongoDB
#     container on :27018 for the run and removes it afterwards.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT/backend"

CONTAINER=derham-test-mongo
if [ -z "${TEST_MONGO_URI:-}" ]; then
  if ! docker ps --format '{{.Names}}' | grep -qx "$CONTAINER"; then
    docker run -d --rm --name "$CONTAINER" -p 27018:27017 mongo:7 >/dev/null
    trap 'docker stop "$CONTAINER" >/dev/null 2>&1 || true' EXIT
  fi
  export TEST_MONGO_URI="mongodb://localhost:27018"
  for _ in $(seq 1 30); do
    docker exec "$CONTAINER" mongosh --quiet --eval 'db.runCommand({ping:1}).ok' >/dev/null 2>&1 && break
    sleep 1
  done
fi

export REQUIRE_INTEGRATION="${REQUIRE_INTEGRATION:-1}"
uv sync --locked --extra dev --quiet
uv run --no-sync pytest "$@"
