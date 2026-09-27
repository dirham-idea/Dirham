#!/usr/bin/env bash
# TEMPLATE — rendered by `scripts/brev.sh up` (placeholders substituted with
# `sed`) into a temp file, then passed to `brev create --startup-script @<file>`.
# The Brev CLI (`brev create --help`) has no flag to pass env vars at create
# time, so config is baked into the script text itself rather than read from
# the environment — never edit the placeholders by hand, edit brev.sh's `up`.
#
# Starts vLLM serving the configured model behind an OpenAI-compatible API,
# and an idle watchdog that deletes the instance once it's no longer earning
# its keep (PRD FR-AI-12, NFR-11).
set -euo pipefail

BREV_HF_MODEL="__BREV_HF_MODEL__"
BREV_HF_REVISION="__BREV_HF_REVISION__"
BREV_VLLM_IMAGE="__BREV_VLLM_IMAGE__"
BREV_LLM_API_KEY="__BREV_LLM_API_KEY__"
BREV_PROFILE="__BREV_PROFILE__"
BREV_IDLE_MINUTES="__BREV_IDLE_MINUTES__"
BREV_MAX_HOURS="__BREV_MAX_HOURS__"
BREV_INSTANCE_NAME="__BREV_INSTANCE_NAME__"
BREV_API_KEY="__BREV_API_KEY__"  # the Brev CLI's own key (NOT the vLLM key) — only used by the watchdog to self-delete

# Cache weights on the biggest disk available, never the (small) workspace volume.
CACHE_DIR="/ephemeral/hf"
[ -d /ephemeral ] || CACHE_DIR="$HOME/hf-cache"
mkdir -p "$CACHE_DIR"

MAX_MODEL_LEN=131072
EXTRA_FLAGS=()
case "$BREV_PROFILE" in
  a6000) MAX_MODEL_LEN=65536 ;;
  h100)  EXTRA_FLAGS+=(--kv-cache-dtype fp8) ;;
esac

docker run -d --name vllm --gpus all --ipc=host --restart unless-stopped \
  -p 8000:8000 \
  -v "$CACHE_DIR:/root/.cache/huggingface" \
  "$BREV_VLLM_IMAGE" \
  --model "$BREV_HF_MODEL" --revision "$BREV_HF_REVISION" --served-model-name qwen3.8-27b \
  --max-model-len "$MAX_MODEL_LEN" --max-num-seqs 8 --gpu-memory-utilization 0.90 \
  --reasoning-parser qwen3 --enable-auto-tool-choice --tool-call-parser qwen3_xml \
  --speculative-config '{"method":"mtp","num_speculative_tokens":3}' \
  --default-chat-template-kwargs '{"enable_thinking": false}' \
  --api-key "$BREV_LLM_API_KEY" \
  "${EXTRA_FLAGS[@]}"

# --- Idle / max-uptime watchdog ---------------------------------------------
# Polls vLLM's own Prometheus metrics for request throughput. No movement in
# vllm:request_success_total for BREV_IDLE_MINUTES, or BREV_MAX_HOURS of
# uptime, deletes this instance via the Brev CLI (never left running).
# Self-delete needs BREV_API_KEY (the CLI's key, distinct from
# BREV_LLM_API_KEY) baked in at create time — if it wasn't provided, this
# loop only logs and the laptop-side guard (`make brev-status` /
# `brev-tunnel`) is the fallback, per the issue's fallback note.
(
  START_EPOCH=$(date +%s)
  LAST_COUNT=""
  LAST_MOVED_EPOCH=$START_EPOCH

  self_delete() {
    echo "[watchdog] deleting $BREV_INSTANCE_NAME: $1"
    if [ -n "$BREV_API_KEY" ] && command -v brev >/dev/null 2>&1; then
      brev login --api-key "$BREV_API_KEY" || true
      brev delete "$BREV_INSTANCE_NAME" || true
    else
      echo "[watchdog] no BREV_API_KEY / brev CLI on the instance — cannot self-delete; rely on the laptop-side guard"
    fi
    exit 0
  }

  while true; do
    sleep 60
    NOW=$(date +%s)
    UPTIME_HOURS=$(( (NOW - START_EPOCH) / 3600 ))
    if [ "$UPTIME_HOURS" -ge "$BREV_MAX_HOURS" ]; then
      self_delete "uptime ${UPTIME_HOURS}h >= BREV_MAX_HOURS=${BREV_MAX_HOURS}h"
    fi

    COUNT=$(curl -fsS http://localhost:8000/metrics 2>/dev/null | grep -E '^vllm:request_success_total' | awk '{s+=$2} END {print s+0}') || COUNT=""
    if [ -n "$COUNT" ]; then
      if [ "$COUNT" != "$LAST_COUNT" ]; then
        LAST_COUNT="$COUNT"
        LAST_MOVED_EPOCH=$NOW
      fi
      IDLE_MINUTES=$(( (NOW - LAST_MOVED_EPOCH) / 60 ))
      if [ "$IDLE_MINUTES" -ge "$BREV_IDLE_MINUTES" ]; then
        self_delete "idle ${IDLE_MINUTES}m >= BREV_IDLE_MINUTES=${BREV_IDLE_MINUTES}m"
      fi
    fi
  done
) >/var/log/derham-watchdog.log 2>&1 &
