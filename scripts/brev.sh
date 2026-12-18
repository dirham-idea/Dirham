#!/usr/bin/env bash
# NVIDIA Brev lifecycle: fills in .env, provisions/tunnels/monitors/tears
# down the shared vLLM GPU instance (PRD FR-AI-11, FR-AI-12, NFR-11).
# Usage: scripts/brev.sh env|use|up|tunnel|guard|status|smoke|logs|down
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
# Overridable so tests can point the script at a throwaway .env.
ENV_FILE="${BREV_ENV_FILE:-$ROOT/.env}"
STATE_DIR="${BREV_STATE_DIR:-$ROOT}"
LEDGER_FILE="$STATE_DIR/.brev-ledger.json"
SESSION_FILE="$STATE_DIR/.brev-session.json"
TUNNEL_PID="$STATE_DIR/.brev-tunnel.pid"
GUARD_PID="$STATE_DIR/.brev-guard.pid"
LOCAL_PORT=8001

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
    # Direct-cloud types: for orgs where the Shadeform-resold types above are
    # listed by `brev search` but rejected by `brev create`.
    l40s)  echo "l40s-48gb.1x,g6e.xlarge" ;;
    *) echo "unknown BREV_PROFILE '$1' (expected a6000|a100|h100|l40s)" >&2; exit 2 ;;
  esac
}

# The most expensive type in each chain — a deliberately conservative ledger
# estimate, since `brev create` may land on any type in the chain.
rate_for_profile() {
  case "$1" in
    a6000) echo "0.68" ;;
    a100)  echo "1.80" ;;
    h100)  echo "3.28" ;;
    l40s)  echo "2.23" ;;
    *) echo "0" ;;
  esac
}

instance_name() { local n; n=$(env_get BREV_INSTANCE_NAME); echo "${n:-derham-llm}"; }
current_profile() { local p="${BREV_PROFILE:-$(env_get BREV_PROFILE)}"; echo "${p:-a100}"; }
instance_listed() { brev ls 2>/dev/null | awk 'NR>1 {print $1}' | grep -qx "$1"; }
instance_status() { brev ls 2>/dev/null | awk -v n="$1" '$1==n {print $2}'; }
pid_alive() { [ -f "$1" ] && kill -0 "$(cat "$1")" 2>/dev/null; }
# `brev port-forward` hands off to an ssh child and exits, so the tunnel is
# tracked by whoever listens on the port, not by the pid we launched.
tunnel_pids() { lsof -nP -iTCP:"$LOCAL_PORT" -sTCP:LISTEN -t 2>/dev/null | sort -u; }
tunnel_up() { [ -n "$(tunnel_pids)" ]; }
# bge-m3 dense / sparse / reranker pooling servers (FR-LAW-01): one ssh
# carries all three (`brev port-forward` takes a single -p per process).
EMBED_FORWARDS="8002:8010 8003:8011 8004:8012 8005:8013"
embed_tunnel_pids() { lsof -nP -iTCP:8002 -sTCP:LISTEN -t 2>/dev/null | sort -u; }
embed_tunnel_up() { [ -n "$(embed_tunnel_pids)" ]; }

session_get() {
  [ -f "$SESSION_FILE" ] || return 0
  python3 -c "import json,sys; print(json.load(open('$SESSION_FILE')).get('$1', ''))"
}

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

# Hours since `up` recorded the session start (0 if there's no session).
session_hours() {
  local started; started=$(session_get started_epoch)
  [ -n "$started" ] || { echo "0"; return; }
  python3 -c "import time; print(round((time.time() - $started) / 3600, 3))"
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

  # LLM_PROVIDER is deliberately NOT touched here — an existing value is
  # never overwritten; switch explicitly with `make brev-use p=brev|ollama`.
  upsert LLM_FALLBACK_PROVIDER ollama
  upsert BREV_LLM_BASE_URL "http://host.docker.internal:$LOCAL_PORT/v1"
  if ! grep -qE '^BREV_LLM_API_KEY=.+' "$ENV_FILE"; then
    local key; key=$(openssl rand -hex 32)
    # Drop an empty placeholder line first so the key is defined exactly once.
    python3 - "$ENV_FILE" <<'PY'
import sys
path = sys.argv[1]
lines = open(path).read().splitlines(keepends=True)
open(path, "w").writelines(l for l in lines if l.strip() != "BREV_LLM_API_KEY=")
PY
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
  upsert LLM_REASONING_COMPLIANCE low
  upsert LLM_REASONING_REGENERATION low
  upsert LLM_REASONING_DISCOVERY off
  upsert BREV_PROFILE a100
  upsert BREV_INSTANCE_NAME derham-llm
  upsert BREV_HF_MODEL "Qwen/Qwen3.8-27B-FP8"
  upsert BREV_HF_REVISION 017b9c7af6b5689d5dd426a76e0bc077eb5ca20a
  upsert BREV_VLLM_IMAGE "vllm/vllm-openai:v0.29.0"
  upsert BREV_EMBED_HF_MODEL "BAAI/bge-m3"
  upsert BREV_EMBED_HF_REVISION 5617a9f61b028005a4858fdac845db406aefb181
  upsert BREV_RERANK_HF_MODEL "BAAI/bge-reranker-v2-m3"
  upsert BREV_RERANK_HF_REVISION 953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e
  upsert BREV_ASR_HF_MODEL "openai/whisper-large-v3-turbo"
  upsert BREV_ASR_HF_REVISION 41f01f3fe87f28c78e2fbf8b568835947dd65ed9
  upsert BREV_IDLE_MINUTES 30
  upsert BREV_MAX_HOURS 12
  upsert BREV_BUDGET_USD 100

  echo "Brev env — by key name only, never values:"
  for k in "${added[@]:-}"; do [ -n "$k" ] && ok "added $k"; done
  for k in "${kept[@]:-}"; do [ -n "$k" ] && ok "kept existing $k"; done
  return 0  # the loops above end on a false `[ -n "" ]` when a list is empty
  if [ "$(env_get LLM_PROVIDER)" != "brev" ]; then
    warn "LLM_PROVIDER is not 'brev' — switch with: make brev-use p=brev"
  fi
}

# Switch LLM_PROVIDER in place (the one key `env` never overwrites), then
# recreate backend/worker so they pick it up.
cmd_use() {
  local provider="${1:-}"
  case "$provider" in
    brev|ollama|openai-compatible|openai|anthropic|google) ;;
    *) echo "usage: $0 use brev|ollama|openai-compatible|openai|anthropic|google" >&2; exit 2 ;;
  esac
  [ -f "$ENV_FILE" ] || cp "$ROOT/.env.example" "$ENV_FILE"
  python3 - "$ENV_FILE" "$provider" <<'PY'
import re, sys
path, provider = sys.argv[1], sys.argv[2]
text = open(path).read()
line = f"LLM_PROVIDER={provider}"
if re.search(r"^LLM_PROVIDER=.*$", text, flags=re.M):
    text = re.sub(r"^LLM_PROVIDER=.*$", line, text, count=1, flags=re.M)
else:
    text = text.rstrip("\n") + "\n" + line + "\n"
open(path, "w").write(text)
PY
  ok "LLM_PROVIDER=$provider"
  if [ -z "${BREV_NO_RECREATE:-}" ] && docker compose ps --status running --services 2>/dev/null | grep -qx backend; then
    docker compose up -d --no-deps backend worker >/dev/null 2>&1 && ok "backend + worker recreated with the new provider"
  fi
}

cmd_up() {
  local profile; profile=$(current_profile)
  local name; name=$(instance_name)

  case "$(instance_status "$name")" in
    RUNNING|DEPLOYING|STARTING)
      ok "reusing instance '$name'"
      cmd_tunnel
      wait_ready
      start_guard
      return 0 ;;
    "") ;;
    *)
      warn "'$name' is $(instance_status "$name") — deleting it before creating a fresh one"
      brev delete "$name" </dev/null >/dev/null 2>&1 || true
      while instance_listed "$name"; do sleep 10; done ;;
  esac

  [ -n "$(env_get BREV_LLM_API_KEY)" ] || { bad "BREV_LLM_API_KEY is empty — run 'make brev-env' first"; exit 1; }

  local rate; rate=$(rate_for_profile "$profile")
  local spent; spent=$(ledger_total)
  local budget; budget=$(env_get BREV_BUDGET_USD); budget="${budget:-100}"
  echo "Provisioning '$name' — profile=$profile chain=$(chain_for_profile "$profile") ≤\$$rate/hr"
  echo "Ledger so far: \$$spent of \$$budget budget"
  local pct; pct=$(python3 -c "print(int(float('$spent') / float('$budget') * 100))" 2>/dev/null || echo 0)
  if [ "$pct" -ge 90 ] && [ -z "${BREV_YES:-}" ]; then
    read -r -p "Ledger is at ${pct}% of budget. Continue anyway? [y/N] " a
    [ "$a" = y ] || { echo "Aborted."; exit 1; }
  fi

  local tmp; tmp=$(mktemp)
  chmod 600 "$tmp"
  # `|` as the sed delimiter: none of the substituted values can contain it.
  sed \
    -e "s|__BREV_HF_MODEL__|$(env_get BREV_HF_MODEL)|" \
    -e "s|__BREV_HF_REVISION__|$(env_get BREV_HF_REVISION)|" \
    -e "s|__BREV_VLLM_IMAGE__|$(env_get BREV_VLLM_IMAGE)|" \
    -e "s|__BREV_LLM_API_KEY__|$(env_get BREV_LLM_API_KEY)|" \
    -e "s|__BREV_PROFILE__|$profile|" \
    -e "s|__BREV_IDLE_MINUTES__|$(env_get BREV_IDLE_MINUTES)|" \
    -e "s|__BREV_MAX_HOURS__|$(env_get BREV_MAX_HOURS)|" \
    -e "s|__BREV_INSTANCE_NAME__|$name|" \
    -e "s|__BREV_EMBED_HF_MODEL__|$(env_get BREV_EMBED_HF_MODEL)|" \
    -e "s|__BREV_EMBED_HF_REVISION__|$(env_get BREV_EMBED_HF_REVISION)|" \
    -e "s|__BREV_RERANK_HF_MODEL__|$(env_get BREV_RERANK_HF_MODEL)|" \
    -e "s|__BREV_RERANK_HF_REVISION__|$(env_get BREV_RERANK_HF_REVISION)|" \
    -e "s|__BREV_ASR_HF_MODEL__|$(env_get BREV_ASR_HF_MODEL)|" \
    -e "s|__BREV_ASR_HF_REVISION__|$(env_get BREV_ASR_HF_REVISION)|" \
    -e "s|__BREV_API_KEY__|$(env_get BREV_API_KEY)|" \
    "$ROOT/scripts/brev/startup.sh" >"$tmp"

  # One type at a time: `brev create` can report success and then have the
  # provider fail the instance (e.g. InsufficientCapacity), leaving a
  # FAILURE row instead of trying the next type — so check the real status,
  # delete a failed attempt, and move on down the chain.
  local type status created=""
  for type in $(chain_for_profile "$profile" | tr ',' ' '); do
    echo "Trying $type..."
    # Record the session BEFORE create, so a timed-out create is still
    # billed in the ledger by `down`.
    python3 -c "
import json, time
json.dump({'name': '$name', 'profile': '$profile', 'type': '$type', 'rate': $rate, 'started_epoch': time.time()}, open('$SESSION_FILE', 'w'))
"
    brev create "$name" --type "$type" --timeout 1200 --startup-script "@$tmp" || true
    status=$(instance_status "$name")
    if [ "$status" = "RUNNING" ]; then
      created="$type"; break
    fi
    warn "$type ended as '${status:-not listed}' — deleting it and trying the next type"
    instance_listed "$name" && brev delete "$name" </dev/null >/dev/null 2>&1 || true
    local tries=0
    while instance_listed "$name" && [ "$tries" -lt 30 ]; do tries=$((tries + 1)); sleep 10; done
    rm -f "$SESSION_FILE"
  done
  rm -f "$tmp"
  [ -n "$created" ] || { bad "no instance type in the $profile chain had capacity — try another BREV_PROFILE later"; exit 1; }
  ok "instance RUNNING on $created"

  cmd_tunnel
  wait_ready
  start_guard
}

wait_ready() {
  local started; started=$(date +%s)
  local tries=0
  echo "Waiting for vLLM (/v1/models through the tunnel)..."
  # -K - reads the header from stdin so the key never shows up in `ps`.
  until printf 'header = "Authorization: Bearer %s"\n' "$(env_get BREV_LLM_API_KEY)" \
      | curl -fsS -m 5 -K - "http://localhost:$LOCAL_PORT/v1/models" >/dev/null 2>&1; do
    tries=$((tries + 1))
    [ "$tries" -gt 180 ] && { bad "vLLM never answered /v1/models after 30 min — check 'make brev-logs'"; exit 1; }
    # The tunnel can die while the instance is still booting; reopen it.
    tunnel_up || cmd_tunnel >/dev/null
    sleep 10
  done
  ok "vLLM ready (waited $(( $(date +%s) - started ))s; session so far $(session_hours) h)"
}

cmd_tunnel() {
  local name; name=$(instance_name)
  if tunnel_up; then
    ok "tunnel already open on :$LOCAL_PORT"
    cmd_embed_tunnel
    return 0
  fi
  if [ "$(uname)" = "Linux" ]; then
    # brev port-forward binds 127.0.0.1 only, which containers can't reach
    # through host-gateway on Linux — use plain ssh against the config
    # `brev refresh` writes instead.
    brev refresh >/dev/null
    nohup ssh -N -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 \
      -L "0.0.0.0:$LOCAL_PORT:localhost:8000" "$name" >"$STATE_DIR/.brev-tunnel.log" 2>&1 &
  else
    nohup brev port-forward "$name" -p "$LOCAL_PORT:8000" >"$STATE_DIR/.brev-tunnel.log" 2>&1 &
  fi
  sleep 5
  if tunnel_up; then
    ok "tunnel opened on host :$LOCAL_PORT -> $name:8000"
  else
    warn "tunnel exited (instance still booting?) — see .brev-tunnel.log; retrying on the next wait"
  fi
  cmd_embed_tunnel
}

cmd_embed_tunnel() {
  local name; name=$(instance_name)
  if embed_tunnel_up; then
    ok "embedding tunnel already open on :8002-8005"
    return 0
  fi
  # Containers reach the host through host-gateway, which on Linux needs a
  # 0.0.0.0 bind; Docker Desktop (macOS) reaches localhost fine.
  local bind=localhost forwards=()
  [ "$(uname)" = "Linux" ] && bind=0.0.0.0
  for f in $EMBED_FORWARDS; do forwards+=(-L "$bind:${f%%:*}:localhost:${f##*:}"); done
  brev refresh >/dev/null
  nohup ssh -N -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 "${forwards[@]}" "$name" \
    >"$STATE_DIR/.brev-embed-tunnel.log" 2>&1 &
  sleep 3
  if embed_tunnel_up; then
    ok "embedding tunnel opened on host :8002-:8005 -> $name:8010-8013"
  else
    warn "embedding tunnel exited — see .brev-embed-tunnel.log; re-run 'make brev-tunnel'"
  fi
}

start_guard() {
  if [ -n "${BREV_KEEP_ON:-}" ]; then
    warn "BREV_KEEP_ON set — no idle guard; the instance bills until 'make brev-down'"
    return 0
  fi
  if pid_alive "$GUARD_PID"; then
    ok "idle guard already running (pid $(cat "$GUARD_PID"))"
    return 0
  fi
  nohup "$ROOT/scripts/brev.sh" guard >>"$STATE_DIR/.brev-guard.log" 2>&1 &
  echo $! >"$GUARD_PID"
  ok "idle guard started (deletes '$(instance_name)' after $(env_get BREV_IDLE_MINUTES) min idle or $(env_get BREV_MAX_HOURS) h uptime)"
}

# Laptop-side idle guard (FR-AI-12). The instance-side watchdog can only
# self-delete when a Brev API key was provided; this one uses the local,
# already-logged-in Brev CLI and works either way. It counts "idle" from
# vLLM's request counter through the tunnel — an unreachable tunnel counts
# as idle too, so a dead tunnel can't keep an instance billing forever.
cmd_guard() {
  # The environment wins over .env, so the guard can be exercised quickly
  # (e.g. BREV_IDLE_MINUTES=1 scripts/brev.sh guard).
  local idle_limit="${BREV_IDLE_MINUTES:-$(env_get BREV_IDLE_MINUTES)}"; idle_limit="${idle_limit:-30}"
  local max_hours="${BREV_MAX_HOURS:-$(env_get BREV_MAX_HOURS)}"; max_hours="${max_hours:-12}"
  local interval="${BREV_GUARD_INTERVAL:-60}"
  local last_count="" last_moved; last_moved=$(date +%s)
  echo "[guard] $(date -u +%FT%TZ) watching '$(instance_name)': idle ${idle_limit}m, max ${max_hours}h"

  while true; do
    sleep "$interval"
    instance_listed "$(instance_name)" || { echo "[guard] instance gone — exiting"; rm -f "$GUARD_PID"; exit 0; }

    local now; now=$(date +%s)
    local count
    count=$(curl -fsS -m 10 "http://localhost:$LOCAL_PORT/metrics" 2>/dev/null \
      | grep -E '^vllm:request_success_total' | awk '{s+=$2} END {print s+0}') || count=""
    if [ -n "$count" ] && [ "$count" != "$last_count" ]; then
      last_count="$count"; last_moved=$now
    fi

    local idle_minutes=$(( (now - last_moved) / 60 ))
    local hours; hours=$(session_hours)
    local reason=""
    [ "$idle_minutes" -ge "$idle_limit" ] && reason="idle ${idle_minutes}m >= ${idle_limit}m"
    python3 -c "import sys; sys.exit(0 if float('$hours') >= float('$max_hours') else 1)" && reason="uptime ${hours}h >= ${max_hours}h"
    if [ -n "$reason" ]; then
      echo "[guard] $(date -u +%FT%TZ) $reason — deleting"
      rm -f "$GUARD_PID"
      BREV_YES=1 cmd_down
      exit 0
    fi
  done
}

cmd_status() {
  local name; name=$(instance_name)
  brev ls || true
  echo
  local rate; rate=$(session_get rate)
  if [ -n "$rate" ]; then
    local hours; hours=$(session_hours)
    echo "Session: profile=$(session_get profile), $hours h at ≤\$$rate/hr ≈ \$$(python3 -c "print(round($hours * $rate, 2))")"
  fi
  echo "Ledger total: \$$(ledger_total) of \$$(env_get BREV_BUDGET_USD) budget (plus the running session)"
  tunnel_up && ok "tunnel up on :$LOCAL_PORT" || warn "tunnel down — 'make brev-tunnel'"
  pid_alive "$GUARD_PID" && ok "idle guard running (pid $(cat "$GUARD_PID"))" || warn "idle guard not running"
  if printf 'header = "Authorization: Bearer %s"\n' "$(env_get BREV_LLM_API_KEY)" \
      | curl -fsS -m 5 -K - "http://localhost:$LOCAL_PORT/v1/models" >/dev/null 2>&1; then
    ok "/v1/models reachable through the tunnel"
  else
    bad "/v1/models not reachable through the tunnel"
  fi
  embed_tunnel_up && ok "embedding tunnel up on :8002-8005" || warn "embedding tunnel down — 'make brev-tunnel'"
  local port label
  for f in "8002 bge-m3 dense" "8003 bge-m3 sparse" "8004 reranker" "8005 whisper"; do
    port=${f%% *}; label=${f#* }
    if printf 'header = "Authorization: Bearer %s"\n' "$(env_get BREV_LLM_API_KEY)" \
        | curl -fsS -m 5 -K - "http://localhost:$port/v1/models" >/dev/null 2>&1; then
      ok "$label reachable on :$port"
    else
      bad "$label not reachable on :$port"
    fi
  done
  curl -fsS -m 5 "http://localhost:$LOCAL_PORT/metrics" 2>/dev/null \
    | grep -E '^vllm:(request_success_total|num_requests_running)' || true
}

cmd_logs() {
  # BREV_LOG_CONTAINER=bge-m3-dense|bge-m3-sparse|bge-reranker for the pooling servers.
  brev exec "$(instance_name)" "sudo docker logs --tail ${BREV_LOG_LINES:-200} ${BREV_LOG_CONTAINER:-vllm} 2>&1"
}

cmd_down() {
  local name; name=$(instance_name)
  if [ -z "${BREV_YES:-}" ]; then
    read -r -p "Delete Brev instance '$name'? [y/N] " a
    [ "$a" = y ] || { echo "Aborted."; exit 1; }
  fi

  local hours; hours=$(session_hours)
  local rate; rate=$(session_get rate); rate="${rate:-$(rate_for_profile "$(current_profile)")}"
  local profile; profile=$(session_get profile); profile="${profile:-$(current_profile)}"

  if instance_listed "$name"; then
    brev delete "$name" </dev/null || true
  fi
  local tries=0
  while instance_listed "$name" && [ "$tries" -lt 30 ]; do tries=$((tries + 1)); sleep 10; done
  if instance_listed "$name"; then
    bad "brev ls still lists '$name' — check the Brev console"
  else
    ok "'$name' no longer listed"
  fi

  for pid in $(tunnel_pids) $(embed_tunnel_pids); do kill "$pid" 2>/dev/null || true; done
  for f in "$TUNNEL_PID" "$GUARD_PID"; do
    pid_alive "$f" && [ "$(cat "$f")" != "$$" ] && kill "$(cat "$f")" 2>/dev/null || true
    rm -f "$f"
  done

  if [ -f "$SESSION_FILE" ]; then
    python3 -c "
import json, datetime
rows = []
try:
    rows = json.load(open('$LEDGER_FILE'))
except Exception:
    pass
rows.append({
    'date': datetime.date.today().isoformat(),
    'profile': '$profile',
    'hours': $hours,
    'rate_usd_per_hour_max': $rate,
    'cost_usd': round($hours * $rate, 2),
})
json.dump(rows, open('$LEDGER_FILE', 'w'), indent=2)
"
    rm -f "$SESSION_FILE"
  fi
  echo "Ledger total now: \$$(ledger_total)"
}

# Direct API checks through the tunnel (issue #63 §8.3), then the full
# feature + accuracy eval through the real app (§8.4–8.5).
cmd_smoke() {
  local base="http://localhost:$LOCAL_PORT/v1"
  local fail=0
  if curl -fsS -m 10 "$base/models" >/dev/null 2>&1; then
    bad "/v1/models answered WITHOUT a key — --api-key is not enforced"; fail=1
  else
    ok "/v1/models rejects requests with no key"
  fi
  BREV_SMOKE_BASE="$base" BREV_SMOKE_KEY="$(env_get BREV_LLM_API_KEY)" BREV_SMOKE_MODEL="$(env_get BREV_LLM_MODEL)" \
    python3 "$ROOT/scripts/brev/api_smoke.py" || fail=1
  BREV_SMOKE_KEY="$(env_get BREV_LLM_API_KEY)" python3 "$ROOT/scripts/brev/embed_smoke.py" || fail=1

  if [ -z "${BREV_SMOKE_API_ONLY:-}" ]; then
    (cd "$ROOT/backend" && uv run --frozen python scripts/brev_eval.py --report "$STATE_DIR/.brev-eval-report.json") || fail=1
  fi
  exit $fail
}

case "${1:-}" in
  env) cmd_env ;;
  use) shift; cmd_use "$@" ;;
  up) cmd_up ;;
  tunnel) cmd_tunnel ;;
  guard) cmd_guard ;;
  status) cmd_status ;;
  logs) cmd_logs ;;
  down) cmd_down ;;
  smoke) cmd_smoke ;;
  *) echo "usage: $0 env|use|up|tunnel|guard|status|smoke|logs|down" >&2; exit 2 ;;
esac
