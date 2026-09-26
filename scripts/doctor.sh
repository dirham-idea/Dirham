#!/usr/bin/env bash
# Checks that every tool and service Derham needs is present. Non-destructive.
set -uo pipefail
cd "$(dirname "$0")/.."

ok()   { printf "  \033[32m✓\033[0m %s\n" "$1"; }
warn() { printf "  \033[33m!\033[0m %s\n" "$1"; }
bad()  { printf "  \033[31m✗\033[0m %s\n" "$1"; FAIL=1; }
FAIL=0

echo "Tools"
for t in docker git make; do command -v "$t" >/dev/null && ok "$t" || bad "$t missing"; done
docker compose version >/dev/null 2>&1 && ok "docker compose" || bad "docker compose plugin missing"
docker info >/dev/null 2>&1 && ok "docker daemon running" || bad "docker daemon not running"
for t in uv pnpm node; do command -v "$t" >/dev/null && ok "$t (local dev / CI parity)" || warn "$t missing — only needed for 'make install/check' outside Docker"; done
command -v gh >/dev/null && ok "gh (agents use it for issues/PRs)" || warn "gh missing — needed by the implement-issue command"

echo "Config"
[ -f .env ] && ok ".env present" || bad ".env missing — run 'make setup'"
if [ -f .env ]; then
  for k in $(grep -oE '^[A-Z_]+=' .env.example | tr -d '='); do
    grep -qE "^$k=" .env || warn "$k not set in .env (see .env.example)"
  done
fi

echo "LLM"
./scripts/llm.sh check || warn "LLM not ready — run 'make llm-setup' (AI features will fail)"

exit $FAIL
