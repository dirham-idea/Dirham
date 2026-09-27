#!/usr/bin/env bash
# Local model management for Derham (Ollama on the HOST, reached from Docker
# via host.docker.internal). Usage: scripts/llm.sh setup|check
set -euo pipefail
cd "$(dirname "$0")/.."

# Model names: .env wins, then these defaults (keep in sync with backend/app/config.py).
env_get() { [ -f .env ] && grep -E "^$1=" .env | tail -1 | cut -d= -f2- | sed 's/[[:space:]]*#.*//' || true; }
OLLAMA_MODEL=${OLLAMA_MODEL:-$(env_get OLLAMA_MODEL)};                         OLLAMA_MODEL=${OLLAMA_MODEL:-qwen3:14b}
SUGGESTIONS_OLLAMA_MODEL=${SUGGESTIONS_OLLAMA_MODEL:-$(env_get SUGGESTIONS_OLLAMA_MODEL)}; SUGGESTIONS_OLLAMA_MODEL=${SUGGESTIONS_OLLAMA_MODEL:-qwen2.5:7b}
OLLAMA_EMBED_MODEL=${OLLAMA_EMBED_MODEL:-$(env_get OLLAMA_EMBED_MODEL)};       OLLAMA_EMBED_MODEL=${OLLAMA_EMBED_MODEL:-nomic-embed-text}
OLLAMA_URL=${OLLAMA_URL:-http://localhost:11434}
MODELS="$OLLAMA_MODEL $SUGGESTIONS_OLLAMA_MODEL $OLLAMA_EMBED_MODEL"

setup() {
  if ! command -v ollama >/dev/null 2>&1; then
    echo "Ollama not found. Installing..."
    if [ "$(uname)" = "Darwin" ]; then brew install ollama; else curl -fsSL https://ollama.com/install.sh | sh; fi
  fi
  if ! curl -fsS "$OLLAMA_URL/api/tags" >/dev/null 2>&1; then
    echo "Starting 'ollama serve' in the background..."
    # On Linux, containers reach the host via host-gateway, so Ollama must not bind to 127.0.0.1 only.
    if [ "$(uname)" = "Linux" ]; then OLLAMA_HOST=0.0.0.0 nohup ollama serve >/dev/null 2>&1 & else nohup ollama serve >/dev/null 2>&1 & fi
    for _ in $(seq 1 20); do curl -fsS "$OLLAMA_URL/api/tags" >/dev/null 2>&1 && break; sleep 1; done
  fi
  # EMBED_ONLY=1 (light laptops, e.g. via `make setup-lite`): embeddings
  # stay on local Ollama regardless of LLM_PROVIDER (services/embedding.py,
  # 768-dim, Qdrant collection template_clauses_1), so only pull the small
  # CPU-friendly embed model — never the full extraction/compliance models.
  local models="$MODELS"
  [ "${EMBED_ONLY:-0}" = "1" ] && models="$OLLAMA_EMBED_MODEL"
  for m in $models; do echo "Pulling $m"; ollama pull "$m"; done
  echo "Ollama ready at $OLLAMA_URL"
}

check() {
  curl -fsS "$OLLAMA_URL/api/tags" >/dev/null 2>&1 || { echo "  Ollama not reachable at $OLLAMA_URL"; return 1; }
  local tags missing=0
  tags=$(curl -fsS "$OLLAMA_URL/api/tags")
  for m in $MODELS; do
    if echo "$tags" | grep -qE "\"$m(:[^\"]*)?\""; then echo "  OK      $m"; else echo "  MISSING $m"; missing=1; fi
  done
  return $missing
}

case "${1:-}" in
  setup) setup ;;
  check) check ;;
  *) echo "usage: $0 setup|check" >&2; exit 2 ;;
esac
