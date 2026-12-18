#!/usr/bin/env bash
# TEMPLATE — rendered by `scripts/brev.sh up` (placeholders substituted with
# `sed`) into a temp file, then passed to `brev create --startup-script @<file>`.
# The Brev CLI (`brev create --help`) has no flag to pass env vars at create
# time, so config is baked into the script text itself rather than read from
# the environment — never edit the placeholders by hand, edit brev.sh's `up`.
#
# Starts vLLM serving the configured model behind an OpenAI-compatible API,
# three small vLLM pooling servers for bge-m3 dense / sparse embeddings and
# the bge-reranker-v2-m3 reranker (FR-LAW-01), and an idle watchdog that deletes the instance once it's no longer earning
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
BREV_EMBED_HF_MODEL="__BREV_EMBED_HF_MODEL__"
BREV_EMBED_HF_REVISION="__BREV_EMBED_HF_REVISION__"
BREV_RERANK_HF_MODEL="__BREV_RERANK_HF_MODEL__"
BREV_RERANK_HF_REVISION="__BREV_RERANK_HF_REVISION__"
BREV_ASR_HF_MODEL="__BREV_ASR_HF_MODEL__"
BREV_ASR_HF_REVISION="__BREV_ASR_HF_REVISION__"
BREV_API_KEY="__BREV_API_KEY__"  # the Brev CLI's own key (NOT the vLLM key) — only used by the watchdog to self-delete

# The startup script isn't guaranteed to run as root on every provider.
SUDO=""
[ "$(id -u)" -eq 0 ] || SUDO="sudo -n"

LOG_DIR=/var/log
$SUDO test -w "$LOG_DIR" 2>/dev/null || LOG_DIR=/tmp
WATCHDOG_LOG="$LOG_DIR/derham-watchdog.log"

# Cache weights on the biggest disk available, never the (small) workspace volume.
CACHE_DIR="/ephemeral/hf"
[ -d /ephemeral ] || CACHE_DIR="$HOME/hf-cache"
$SUDO mkdir -p "$CACHE_DIR"

MAX_MODEL_LEN=131072
EXTRA_FLAGS=()
case "$BREV_PROFILE" in
  # 48 GB, and the pooling servers below take ~15% of it: 32k keeps one
  # max-length sequence inside the KV cache that's left.
  a6000) MAX_MODEL_LEN=32768 ;;
  # Also 48 GB (46 GB usable). Measured on derham-llm: at 0.80 next to the
  # pooling servers (~5.7 GB together), 65k fits and 131k doesn't.
  l40s)  MAX_MODEL_LEN=65536 ;;
  h100)  EXTRA_FLAGS+=(--kv-cache-dtype fp8) ;;
esac

# The key goes in through an env file (vLLM reads VLLM_API_KEY), never as a
# command-line flag — `--api-key <key>` would sit in every `ps`/`systemctl
# status` on the instance.
KEY_FILE=$(mktemp)
chmod 600 "$KEY_FILE"
printf 'VLLM_API_KEY=%s\n' "$BREV_LLM_API_KEY" >"$KEY_FILE"

# bge-m3 dense, bge-m3 sparse and the reranker: vLLM serves one pooling task
# per process (since v0.21), so each is its own container on its own port
# (8010/8011/8012, tunnelled to 8002/8003/8004 by `make brev-tunnel`). They
# start first and each takes a small, fixed GPU share; vLLM checks that share
# against the memory free at its own start, so the LLM below starts last and
# leaves them room (0.80 instead of 0.90).
POOLING_GPU_SHARE=0.05
start_pooling() {
  local name="$1" port="$2" model="$3" revision="$4"; shift 4
  $SUDO docker run -d --name "$name" --gpus all --ipc=host --restart unless-stopped \
    -p "$port:8000" \
    --env-file "$KEY_FILE" \
    -v "$CACHE_DIR:/root/.cache/huggingface" \
    "$BREV_VLLM_IMAGE" \
    --model "$model" --revision "$revision" --runner pooling \
    --gpu-memory-utilization "$POOLING_GPU_SHARE" "$@"
}
start_pooling bge-m3-dense 8010 "$BREV_EMBED_HF_MODEL" "$BREV_EMBED_HF_REVISION" \
  --served-model-name bge-m3 \
  --hf-overrides '{"architectures": ["BgeM3EmbeddingModel"]}' --pooler-config.task embed
start_pooling bge-m3-sparse 8011 "$BREV_EMBED_HF_MODEL" "$BREV_EMBED_HF_REVISION" \
  --served-model-name bge-m3 \
  --hf-overrides '{"architectures": ["BgeM3EmbeddingModel"]}' --pooler-config.task token_classify
start_pooling bge-reranker 8012 "$BREV_RERANK_HF_MODEL" "$BREV_RERANK_HF_REVISION" \
  --served-model-name bge-reranker-v2-m3

# Whisper for Dirham Avocat's meeting recordings (OpenAI-compatible
# /v1/audio/transcriptions), tunnelled to :8005. Not a pooling model, but it
# is small and starts the same way: before the LLM, with a fixed share.
# The vLLM image ships without its audio extras ("Please install
# vllm[audio]"), so a thin image adds them, plus ffmpeg for the webm/m4a
# files phones record.
WHISPER_IMAGE="derham-whisper:${BREV_VLLM_IMAGE##*:}"
printf 'FROM %s\nRUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/* && pip install --no-cache-dir soundfile librosa av\n' "$BREV_VLLM_IMAGE" \
  | $SUDO docker build -q -t "$WHISPER_IMAGE" - >/dev/null
$SUDO docker run -d --name whisper --gpus all --ipc=host --restart unless-stopped \
  -p 8013:8000 \
  --env-file "$KEY_FILE" \
  -v "$CACHE_DIR:/root/.cache/huggingface" \
  "$WHISPER_IMAGE" \
  --model "$BREV_ASR_HF_MODEL" --revision "$BREV_ASR_HF_REVISION" \
  --served-model-name whisper-large-v3-turbo \
  --gpu-memory-utilization "$POOLING_GPU_SHARE"

# Wait (bounded) until each pooling server answers /health, so its memory is
# allocated before the LLM measures what's free. A pooling server that never
# comes up must not keep the LLM from starting: chat/extraction still work,
# and /health/llm reports the missing embedder.
for port in 8010 8011 8012 8013; do
  for _ in $(seq 1 60); do
    curl -fsS -m 2 "http://localhost:$port/health" >/dev/null 2>&1 && break
    sleep 5
  done
done

# --language-model-only: Qwen3.8 ships a vision encoder we never use — skipping
# it frees VRAM for KV cache (tightest on the 48 GB a6000 tier).
$SUDO docker run -d --name vllm --gpus all --ipc=host --restart unless-stopped \
  -p 8000:8000 \
  --env-file "$KEY_FILE" \
  -v "$CACHE_DIR:/root/.cache/huggingface" \
  "$BREV_VLLM_IMAGE" \
  --model "$BREV_HF_MODEL" --revision "$BREV_HF_REVISION" --served-model-name qwen3.8-27b \
  --max-model-len "$MAX_MODEL_LEN" --max-num-seqs 8 --gpu-memory-utilization 0.80 \
  --language-model-only \
  --reasoning-parser qwen3 --enable-auto-tool-choice --tool-call-parser qwen3_xml \
  --speculative-config '{"method":"mtp","num_speculative_tokens":3}' \
  --default-chat-template-kwargs '{"enable_thinking": false}' \
  ${EXTRA_FLAGS[@]+"${EXTRA_FLAGS[@]}"}
rm -f "$KEY_FILE"

# Self-delete needs the Brev CLI on the instance and BREV_API_KEY (a
# read-write Brev API key, created in the Brev console). Without them the
# watchdog only logs, and the laptop-side guard (`scripts/brev.sh guard`,
# started by `make brev-up`) is what deletes an idle instance.
if [ -n "$BREV_API_KEY" ] && ! command -v brev >/dev/null 2>&1; then
  curl -fsSL https://raw.githubusercontent.com/brevdev/brev-cli/main/bin/install-latest.sh | $SUDO bash >>"$WATCHDOG_LOG" 2>&1 || true
fi

# --- Idle / max-uptime watchdog ---------------------------------------------
# Polls vLLM's own Prometheus metrics for request throughput. No movement in
# vllm:request_success_total for BREV_IDLE_MINUTES, or BREV_MAX_HOURS of
# uptime, deletes this instance via the Brev CLI (never left running).
(
  START_EPOCH=$(date +%s)
  LAST_COUNT=""
  LAST_MOVED_EPOCH=$START_EPOCH

  self_delete() {
    echo "[watchdog] $(date -u +%FT%TZ) deleting $BREV_INSTANCE_NAME: $1"
    if [ -n "$BREV_API_KEY" ] && command -v brev >/dev/null 2>&1; then
      # Newer CLIs take --api-key; older ones only --token.
      brev login --api-key "$BREV_API_KEY" >/dev/null 2>&1 || brev login --token "$BREV_API_KEY" >/dev/null 2>&1 || true
      brev delete "$BREV_INSTANCE_NAME" || true
    else
      echo "[watchdog] no BREV_API_KEY / brev CLI on the instance — cannot self-delete; the laptop-side guard handles it"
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
) >>"$WATCHDOG_LOG" 2>&1 &
