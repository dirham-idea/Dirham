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

env_get() { [ -f .env ] && grep -E "^$1=" .env | tail -1 | cut -d= -f2- | sed 's/[[:space:]]*#.*//' || true; }
provider=$(env_get LLM_PROVIDER); provider=${provider:-ollama}

echo "LLM"
if [ "$provider" = "brev" ]; then
  command -v brev >/dev/null 2>&1 && ok "brev CLI installed" || bad "brev CLI missing — see AGENTS.md 'Model layer'"
  if command -v brev >/dev/null 2>&1; then
    brev ls >/dev/null 2>&1 && ok "brev logged in" || bad "brev not logged in — run 'brev login'"
  fi
  for k in BREV_LLM_BASE_URL BREV_LLM_API_KEY BREV_LLM_MODEL; do
    [ -n "$(env_get "$k")" ] && ok "$k set" || bad "$k not set in .env — run 'make brev-env'"
  done
  base_url=$(env_get BREV_LLM_BASE_URL)
  # BREV_LLM_BASE_URL is what the containers use; host.docker.internal
  # doesn't resolve on the host itself, so probe the tunnel via localhost.
  host_url=${base_url/host.docker.internal/localhost}
  # -K - reads the header from stdin, keeping the key out of `ps`.
  if [ -n "$base_url" ] && printf 'header = "Authorization: Bearer %s"\n' "$(env_get BREV_LLM_API_KEY)" \
      | curl -fsS --max-time 5 -K - "$host_url/models" >/dev/null 2>&1; then
    ok "Brev vLLM reachable at $base_url (tunnel open)"
  else
    warn "Brev vLLM not reachable at $base_url — run 'make brev-up && make brev-tunnel'"
  fi
  fallback=$(env_get LLM_FALLBACK_PROVIDER); fallback=${fallback:-ollama}
  if [ "$fallback" = "ollama" ]; then
    ./scripts/llm.sh check || warn "fallback Ollama models not pulled — falling back to Brev-down would fail too (run 'make llm-setup')"
  fi
elif [ "${SKIP_LLM:-0}" = "1" ]; then
  # Lite mode: no local Ollama expected. Only check a remote one if .env points at it.
  url=$(env_get OLLAMA_BASE_URL)
  case "$url" in
    ""|*host.docker.internal*|*localhost*|*127.0.0.1*|*ollama:11434*)
      warn "lite mode: no LLM configured — AI features (treatment, compliance, suggestions) are disabled. Run 'make brev-env && make brev-tunnel' for AI features" ;;
    *)
      curl -fsS --max-time 5 "$url/api/tags" >/dev/null 2>&1 \
        && ok "remote Ollama reachable at $url" \
        || warn "remote Ollama at $url not reachable — AI features will fail" ;;
  esac
else
  ./scripts/llm.sh check || warn "LLM not ready — run 'make llm-setup', or use 'make setup-lite' on light laptops (AI features will fail)"
fi

exit $FAIL
