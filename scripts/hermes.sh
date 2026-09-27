#!/usr/bin/env bash
# Hermes Agent lifecycle: fills in .env, renders its config.yaml from
# whichever LLM_PROVIDER Derham is already using, and starts/stops the
# optional `hermes` docker-compose service (PRD FR-AI-10, #62).
# Usage: scripts/hermes.sh env|config|up|down|status|logs
#
# NOTE: written against Hermes's documented config format
# (https://hermes-agent.nousresearch.com/docs/user-guide/configuration,
# .../docs/reference/mcp-config-reference) but NOT exercised against a
# real running Hermes instance — see the #62 PR body for what's still
# required before this ships to a demo.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
ENV_FILE="$ROOT/.env"
DATA_DIR="$ROOT/hermes-data"

ok()   { printf "  \033[32m✓\033[0m %s\n" "$1"; }
warn() { printf "  \033[33m!\033[0m %s\n" "$1"; }
bad()  { printf "  \033[31m✗\033[0m %s\n" "$1"; }

env_get() { [ -f "$ENV_FILE" ] && grep -E "^$1=" "$ENV_FILE" | tail -1 | cut -d= -f2- | sed 's/[[:space:]]*#.*//' || true; }

cmd_env() {
  [ -f "$ENV_FILE" ] || cp "$ROOT/.env.example" "$ENV_FILE"
  local added=() kept=()

  upsert() {
    local key="$1" value="$2"
    if grep -qE "^$key=" "$ENV_FILE"; then
      kept+=("$key")
    else
      printf '%s=%s\n' "$key" "$value" >>"$ENV_FILE"
      added+=("$key")
    fi
  }

  upsert HERMES_BASE_URL "http://hermes:8642/v1"
  if ! grep -qE '^HERMES_API_KEY=' "$ENV_FILE"; then
    local key; key=$(openssl rand -hex 32)
    printf 'HERMES_API_KEY=%s\n' "$key" >>"$ENV_FILE"
    added+=("HERMES_API_KEY (generated)")
  else
    kept+=("HERMES_API_KEY")
  fi
  upsert HERMES_MODEL hermes
  upsert HERMES_TIMEOUT 120
  upsert MCP_IDENTITY_HEADER "X-Derham-Identity"

  echo "Hermes env — by key name only, never values:"
  for k in "${added[@]:-}"; do [ -n "$k" ] && ok "added $k"; done
  for k in "${kept[@]:-}"; do [ -n "$k" ] && ok "kept existing $k"; done
  return 0  # the loops above end on a false `[ -n "" ]` when a list is empty
}

# Picks the OpenAI-compatible endpoint Hermes's own model should call,
# mirroring whatever LLM_PROVIDER Derham itself is configured for — so
# Hermes's answers use the same model as the rest of the app rather than a
# second, inconsistently-configured one.
cmd_model_endpoint() {
  local provider; provider=$(env_get LLM_PROVIDER); provider=${provider:-ollama}
  case "$provider" in
    brev)
      echo "$(env_get BREV_LLM_MODEL) $(env_get BREV_LLM_BASE_URL) $(env_get BREV_LLM_API_KEY)"
      ;;
    ollama)
      local base; base=$(env_get OLLAMA_BASE_URL); base=${base:-http://host.docker.internal:11434}
      echo "$(env_get OLLAMA_MODEL) ${base%/}/v1 not-required"
      ;;
    openai)
      echo "$(env_get OPENAI_MODEL) https://api.openai.com/v1 $(env_get OPENAI_API_KEY)"
      ;;
    openai-compatible)
      echo "$(env_get GROQ_MODEL) $(env_get GROQ_BASE_URL) $(env_get GROQ_API_KEY)"
      ;;
    *)
      echo "unsupported LLM_PROVIDER='$provider' for Hermes (needs an OpenAI-compatible endpoint) — falling back to Ollama" >&2
      local base; base=$(env_get OLLAMA_BASE_URL); base=${base:-http://host.docker.internal:11434}
      echo "$(env_get OLLAMA_MODEL) ${base%/}/v1 not-required"
      ;;
  esac
}

cmd_config() {
  mkdir -p "$DATA_DIR"
  local model_id model_base_url model_api_key
  read -r model_id model_base_url model_api_key < <(cmd_model_endpoint)

  sed \
    -e "s#__HERMES_MODEL_ID__#$model_id#" \
    -e "s#__HERMES_MODEL_BASE_URL__#$model_base_url#" \
    -e "s#__HERMES_MODEL_API_KEY__#$model_api_key#" \
    -e "s#__HERMES_API_SERVER_KEY__#$(env_get HERMES_API_KEY)#" \
    -e "s#__MCP_BRIDGE_URL__#http://backend:8000/mcp-bridge/mcp#" \
    -e "s#__MCP_IDENTITY_HEADER__#$(env_get MCP_IDENTITY_HEADER)#" \
    "$ROOT/scripts/hermes/config.yaml.template" >"$DATA_DIR/config.yaml"
  ok "wrote hermes-data/config.yaml (model: $model_id via $model_base_url)"
}

cmd_up() {
  cmd_config
  docker compose --profile hermes up -d hermes
  ok "started — waiting for it to answer /v1/models"
  local tries=0
  # HERMES_BASE_URL is the in-network address the backend uses; from the
  # host, Hermes is reached through its published port. -K - keeps the key
  # out of `ps`.
  local host_url; host_url=$(env_get HERMES_BASE_URL); host_url=${host_url/\/\/hermes:/\/\/localhost:}
  until printf 'header = "Authorization: Bearer %s"\n' "$(env_get HERMES_API_KEY)" \
      | curl -fsS -m 5 -K - "$host_url/models" >/dev/null 2>&1; do
    tries=$((tries + 1))
    [ "$tries" -gt 30 ] && { bad "Hermes never answered /v1/models after 5 min"; exit 1; }
    sleep 10
  done
  ok "ready"
}

cmd_down() {
  docker compose --profile hermes stop hermes
  ok "stopped (container kept — 'docker compose --profile hermes down' to remove)"
}

cmd_status() {
  docker compose --profile hermes ps hermes || true
  if curl -fsS "$(env_get HERMES_BASE_URL)/models" -H "Authorization: Bearer $(env_get HERMES_API_KEY)" >/dev/null 2>&1; then
    ok "/v1/models reachable at $(env_get HERMES_BASE_URL)"
  else
    warn "/v1/models not reachable at $(env_get HERMES_BASE_URL)"
  fi
}

cmd_logs() {
  docker compose --profile hermes logs -f --tail 200 hermes
}

case "${1:-}" in
  env) cmd_env ;;
  config) cmd_config ;;
  up) cmd_up ;;
  down) cmd_down ;;
  status) cmd_status ;;
  logs) cmd_logs ;;
  *) echo "usage: $0 env|config|up|down|status|logs" >&2; exit 2 ;;
esac
