#!/usr/bin/env bash
# The critical "did we break the project?" checks. CI runs exactly this.
# Usage: scripts/check.sh [backend|frontend|lawyer|compose|all]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

backend() {
  echo "▶ backend: lockfile, critical lint, import smoke test"
  cd "$ROOT/backend"
  uv sync --locked --extra dev --quiet
  # Syntax errors, undefined names, broken comparisons — never style.
  uvx ruff check app scripts --select E9,F63,F7,F82 --output-format "${RUFF_FORMAT:-concise}"
  # Import every entrypoint with template env: catches bad imports / settings.
  ( set -a; . "$ROOT/.env.example"; set +a
    uv run --no-sync python -c "import app.main, app.worker; print('  import OK')" )
}

brev_scripts() {
  echo "▶ brev scripts: syntax only (CI never creates instances or calls an LLM)"
  bash -n "$ROOT/scripts/brev.sh"
  bash -n "$ROOT/scripts/brev/startup.sh"
  python3 -m py_compile "$ROOT/scripts/brev/api_smoke.py"
  echo "  syntax OK"
}

hermes_scripts() {
  echo "▶ hermes scripts: syntax only (CI never starts Hermes or calls an LLM)"
  bash -n "$ROOT/scripts/hermes.sh"
  echo "  syntax OK"
}

frontend() {
  echo "▶ frontend: frozen install, typecheck, build"
  cd "$ROOT/frontend"
  pnpm install --frozen-lockfile --silent
  pnpm exec tsc --noEmit -p .
  pnpm exec vite build --logLevel warn
}

lawyer() {
  echo "▶ lawyer: frozen install, typecheck, build"
  cd "$ROOT/lawyer"
  pnpm install --frozen-lockfile --silent
  pnpm exec tsc --noEmit -p .
  pnpm exec vite build --logLevel warn
}

compose() {
  echo "▶ compose: dev + prod + deploy config valid"
  cd "$ROOT"
  [ -f .env ] || { cp .env.example .env; trap 'rm -f "$ROOT/.env"' EXIT; }
  docker compose -f docker-compose.yml config -q
  docker compose -f docker-compose.yml -f docker-compose.prod.yml config -q
  # The VPS deploy overlay ships on every merge to main (cd.yml): validate it too.
  IMAGE_TAG=check docker compose -f docker-compose.yml -f docker-compose.prod.yml -f docker-compose.deploy.yml config -q
  echo "  compose OK"
}

case "${1:-all}" in
  backend) backend ;;
  frontend) frontend ;;
  lawyer) lawyer ;;
  compose) compose ;;
  all) backend; frontend; lawyer; compose; brev_scripts; hermes_scripts ;;
  *) echo "usage: $0 [backend|frontend|lawyer|compose|all]" >&2; exit 2 ;;
esac
