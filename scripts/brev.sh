#!/usr/bin/env bash
# NVIDIA Brev lifecycle: fills in .env, provisions/tunnels/monitors/tears
# down the shared vLLM GPU instance (PRD FR-AI-11, FR-AI-12, NFR-11).
# Usage: scripts/brev.sh env|up|tunnel|status|smoke|logs|down
#
# NOTE on `brev create`'s flags/behavior: this script was written against
# `brev create --help` and the Brev docs referenced in issue #63, but has
# NOT been exercised against a real instance (no credits were spent
# implementing this — see the PR body). Confirm the flags below on the
# first real `make brev-up` before relying on it, per issue #63 §8.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
ENV_FILE="$ROOT/.env"
LEDGER_FILE="$ROOT/.brev-ledger.json"

# --- shared helpers ----------------------------------------------------------
ok()   { printf "  \033[32m✓\033[0m %s\n" "$1"; }
warn() { printf "  \033[33m!\033[0m %s\n" "$1"; }
bad()  { printf "  \033[31m✗\033[0m %s\n" "$1"; }

env_get() { [ -f "$ENV_FILE" ] && grep -E "^$1=" "$ENV_FILE" | tail -1 | cut -d= -f2- | sed 's/[[:space:]]*#.*//' || true; }

# Instance type chains, cheapest first (NFR-11: never multi-GPU, never >$3.30/hr).
chain_for_profile() {
  case "$1" in
    a6000) echo "hyperstack_A6000,massedcompute_A6000_base,massedcompute_A6000" ;;
    a100)  echo "hyperstack_A100_80G,massedcompute_A100_sxm4_80G,massedcompute_A100_sxm4_80G_DGX,denvr_A100_sxm4_80G" ;;
    h100)  echo "hyperstack_H100,massedcompute_H100" ;;
    *) echo "unknown BREV_PROFILE '$1' (expected a6000|a100|h100)" >&2; exit 2 ;;
  esac
}

rate_for_profile() {
  case "$1" in
    a6000) echo "0.68" ;;
    a100)  echo "1.80" ;;
    h100)  echo "3.28" ;;
  esac
}

instance_name() { env_get BREV_INSTANCE_NAME 2>/dev/null; }

ledger_total() {
  [ -f "$LEDGER_FILE" ] || { echo "0"; return; }
  python3 -c "
import json
try:
    rows = json.load(open('$LEDGER_FILE'))
except Exception:
    rows = []
print(round(sum(r.get('cost_usd', 0) for r in rows), 2))
"
}

# --- subcommands --------------------------------------------------------------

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

  upsert LLM_PROVIDER brev
  upsert LLM_FALLBACK_PROVIDER ollama
  upsert BREV_LLM_BASE_URL "http://host.docker.internal:8001/v1"
  if ! grep -qE '^BREV_LLM_API_KEY=' "$ENV_FILE"; then
    local key; key=$(openssl rand -hex 32)
    printf 'BREV_LLM_API_KEY=%s\n' "$key" >>"$ENV_FILE"
    added+=("BREV_LLM_API_KEY (generated)")
  else
    kept+=("BREV_LLM_API_KEY")
  fi
  upsert BREV_LLM_MODEL qwen3.8-27b
  upsert BREV_LLM_TIMEOUT 300
  upsert LLM_REASONING_EXTRACTION off
  upsert LLM_REASONING_CLASSIFIER off
  upsert LLM_REASONING_SUGGESTIONS off
  upsert LLM_REASONING_COMPLIANCE medium
  upsert LLM_REASONING_REGENERATION low
  upsert BREV_PROFILE a100
  upsert BREV_INSTANCE_NAME derham-llm
  upsert BREV_HF_MODEL "Qwen/Qwen3.8-27B-FP8"
  upsert BREV_HF_REVISION 017b9c7af6b5689d5dd426a76e0bc077eb5ca20a
  upsert BREV_VLLM_IMAGE "vllm/vllm-openai:v0.29.0"
  upsert BREV_IDLE_MINUTES 30
  upsert BREV_MAX_HOURS 12
  upsert BREV_BUDGET_USD 100

  echo "Brev env — by key name only, never values:"
  for k in "${added[@]:-}"; do [ -n "$k" ] && ok "added $k"; done
  for k in "${kept[@]:-}"; do [ -n "$k" ] && ok "kept existing $k"; done
}

cmd_up() {
  local profile="${BREV_PROFILE:-$(env_get BREV_PROFILE)}"; profile="${profile:-a100}"
  local name; name=$(instance_name); name="${name:-derham-llm}"

  if brev ls 2>/dev/null | grep -q "$name"; then
    ok "reusing running instance '$name'"
    return 0
  fi

  local rate; rate=$(rate_for_profile "$profile")
  local spent; spent=$(ledger_total)
  local budget; budget=$(env_get BREV_BUDGET_USD); budget="${budget:-100}"
  echo "Provisioning '$name' — profile=$profile chain=$(chain_for_profile "$profile") ~\$$rate/hr"
  echo "Ledger so far: \$$spent of \$$budget budget"
  local pct; pct=$(python3 -c "print(int(float('$spent') / float('$budget') * 100))" 2>/dev/null || echo 0)
  if [ "$pct" -ge 90 ]; then
    read -p "Ledger is at ${pct}% of budget. Continue anyway? [y/N] " a
    [ "$a" = y ] || { echo "Aborted."; exit 1; }
  fi

  local tmp; tmp=$(mktemp)
  sed \
    -e "s#__BREV_HF_MODEL__#$(env_get BREV_HF_MODEL)#" \
    -e "s#__BREV_HF_REVISION__#$(env_get BREV_HF_REVISION)#" \
    -e "s#__BREV_VLLM_IMAGE__#$(env_get BREV_VLLM_IMAGE)#" \
    -e "s#__BREV_LLM_API_KEY__#$(env_get BREV_LLM_API_KEY)#" \
    -e "s#__BREV_PROFILE__#$profile#" \
    -e "s#__BREV_IDLE_MINUTES__#$(env_get BREV_IDLE_MINUTES)#" \
    -e "s#__BREV_MAX_HOURS__#$(env_get BREV_MAX_HOURS)#" \
    -e "s#__BREV_INSTANCE_NAME__#$name#" \
    -e "s#__BREV_API_KEY__#$(env_get BREV_API_KEY 2>/dev/null)#" \
    "$ROOT/scripts/brev/startup.sh" >"$tmp"

  local started; started=$(date +%s)
  brev create "$name" --type "$(chain_for_profile "$profile")" --startup-script "@$tmp"
  rm -f "$tmp"

  echo "Waiting for the tunnel and /v1/models..."
  cmd_tunnel
  local tries=0
  until curl -fsS "$(env_get BREV_LLM_BASE_URL)/models" -H "Authorization: Bearer $(env_get BREV_LLM_API_KEY)" >/dev/null 2>&1; do
    tries=$((tries + 1))
    [ "$tries" -gt 90 ] && { bad "vLLM never answered /v1/models after 15 min"; exit 1; }
    sleep 10
  done
  local ready_seconds=$(( $(date +%s) - started ))
  ok "ready in ${ready_seconds}s"
}

cmd_tunnel() {
  local name; name=$(instance_name); name="${name:-derham-llm}"
  if lsof -i :8001 >/dev/null 2>&1; then
    ok "tunnel already open on :8001"
    return 0
  fi
  if [ "$(uname)" = "Linux" ]; then
    # brev port-forward binds 127.0.0.1 only, which containers can't reach
    # through host-gateway on Linux — use plain ssh against the config
    # `brev refresh` writes instead.
    brev refresh
    nohup ssh -N -L 0.0.0.0:8001:localhost:8000 "$name" >/tmp/derham-brev-tunnel.log 2>&1 &
  else
    nohup brev port-forward "$name" -p 8001:8000 >/tmp/derham-brev-tunnel.log 2>&1 &
  fi
  sleep 2
  ok "tunnel opened on host :8001 -> $name:8000"
}

cmd_status() {
  local name; name=$(instance_name); name="${name:-derham-llm}"
  brev ls || true
  echo
  echo "Ledger total: \$$(ledger_total) of \$$(env_get BREV_BUDGET_USD) budget"
  echo
  local base_url; base_url=$(env_get BREV_LLM_BASE_URL)
  local key; key=$(env_get BREV_LLM_API_KEY)
  if curl -fsS "$base_url/models" -H "Authorization: Bearer $key" >/dev/null 2>&1; then
    ok "/v1/models reachable at $base_url"
  else
    bad "/v1/models not reachable at $base_url"
  fi
  curl -fsS "http://localhost:8001/metrics" 2>/dev/null | grep -E '^vllm:(request_success_total|num_requests_running)' || warn "/metrics not reachable (tunnel open? run 'make brev-tunnel')"
}

cmd_logs() {
  local name; name=$(instance_name); name="${name:-derham-llm}"
  brev shell "$name" -- docker logs -f --tail 200 vllm
}

cmd_down() {
  local name; name=$(instance_name); name="${name:-derham-llm}"
  read -p "Delete Brev instance '$name'? [y/N] " a
  [ "$a" = y ] || { echo "Aborted."; exit 1; }

  local rate; rate=$(rate_for_profile "$(env_get BREV_PROFILE)")
  local started_file="/tmp/derham-brev-${name}-started"
  local hours="0"
  [ -f "$started_file" ] && hours=$(python3 -c "
import time
print(round((time.time() - $(cat "$started_file")) / 3600, 2))
")
  brev delete "$name"
  if brev ls 2>/dev/null | grep -q "$name"; then
    bad "brev ls still lists '$name' after delete"
  else
    ok "'$name' no longer listed"
  fi

  python3 -c "
import json, datetime
rows = []
try:
    rows = json.load(open('$LEDGER_FILE'))
except Exception:
    pass
rows.append({
    'date': datetime.date.today().isoformat(),
    'type': '$(env_get BREV_PROFILE)',
    'hours': $hours,
    'cost_usd': round($hours * $rate, 2),
})
json.dump(rows, open('$LEDGER_FILE', 'w'), indent=2)
"
  echo "Ledger total now: \$$(ledger_total)"
}

cmd_smoke() {
  # Basic reachability + auth + schema smoke against the tunnel (issue #63
  # §8.3). This intentionally does NOT include the §8.5 accuracy eval
  # (synthetic fixtures scored for exact clause/violation recall) — that
  # needs prompt/reasoning tuning against a real running model, which is
  # part of the live verification this repo defers until credits are
  # actually spent (see the PR body). Extend this function with that eval
  # once §8 is run for real.
  local base_url; base_url=$(env_get BREV_LLM_BASE_URL)
  local key; key=$(env_get BREV_LLM_API_KEY)
  local fail=0

  if curl -fsS "$base_url/models" >/dev/null 2>&1; then
    bad "/v1/models answered WITHOUT a key — --api-key is not enforced"; fail=1
  else
    ok "/v1/models correctly rejects requests with no key"
  fi

  if curl -fsS "$base_url/models" -H "Authorization: Bearer $key" >/dev/null 2>&1; then
    ok "/v1/models reachable with the configured key"
  else
    bad "/v1/models unreachable even with the key"; fail=1
  fi

  exit $fail
}

case "${1:-}" in
  env) cmd_env ;;
  up) cmd_up ;;
  tunnel) cmd_tunnel ;;
  status) cmd_status ;;
  logs) cmd_logs ;;
  down) cmd_down ;;
  smoke) cmd_smoke ;;
  *) echo "usage: $0 env|up|tunnel|status|smoke|logs|down" >&2; exit 2 ;;
esac
