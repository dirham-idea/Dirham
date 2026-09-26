COMPOSE_FILE = docker-compose.yml

# Local LLM used by the backend (see backend/app/config.py):
#   OLLAMA_MODEL             - main model for extraction/compliance (large, accurate)
#   SUGGESTIONS_OLLAMA_MODEL - smaller/faster model for the interactive suggestions loop
#   OLLAMA_EMBED_MODEL       - embedding model for the Qdrant-backed template search
OLLAMA_MODEL ?= qwen3:14b
SUGGESTIONS_OLLAMA_MODEL ?= qwen2.5:7b
OLLAMA_EMBED_MODEL ?= nomic-embed-text

.PHONY: up down logs build restart shell setup-llm check-llm

up:
	docker compose -f $(COMPOSE_FILE) up -d --build

down:
	docker compose -f $(COMPOSE_FILE) down

build:
	docker compose -f $(COMPOSE_FILE) build

logs:
	docker compose -f $(COMPOSE_FILE) logs -f

restart:
	docker compose -f $(COMPOSE_FILE) down
	docker compose -f $(COMPOSE_FILE) up -d --build

shell:
	docker compose -f $(COMPOSE_FILE) exec backend sh

# Prerequisite: the backend calls out to Ollama running on the HOST machine
# (not inside Docker) at OLLAMA_BASE_URL=http://host.docker.internal:11434.
# Run this once before `make up` on a fresh machine.
setup-llm:
	@command -v ollama >/dev/null 2>&1 || { \
		echo "Ollama not found. Installing..."; \
		if [ "$$(uname)" = "Darwin" ]; then \
			brew install ollama; \
		else \
			curl -fsSL https://ollama.com/install.sh | sh; \
		fi; \
	}
	@echo "Starting Ollama (safe to ignore if already running)..."
	@ollama serve >/dev/null 2>&1 & sleep 2 || true
	@echo "Pulling required models: $(OLLAMA_MODEL), $(SUGGESTIONS_OLLAMA_MODEL), $(OLLAMA_EMBED_MODEL)"
	ollama pull $(OLLAMA_MODEL)
	ollama pull $(SUGGESTIONS_OLLAMA_MODEL)
	ollama pull $(OLLAMA_EMBED_MODEL)
	@echo "Done. Ollama is ready at http://localhost:11434"

# Quick sanity check that Ollama and the required models are actually present.
check-llm:
	@command -v ollama >/dev/null 2>&1 || { echo "Ollama is not installed — run 'make setup-llm'"; exit 1; }
	@curl -fsS http://localhost:11434/api/tags >/dev/null 2>&1 || { echo "Ollama isn't running — start it with 'ollama serve'"; exit 1; }
	@for model in $(OLLAMA_MODEL) $(SUGGESTIONS_OLLAMA_MODEL) $(OLLAMA_EMBED_MODEL); do \
		curl -fsS http://localhost:11434/api/tags | grep -qE "\"$$model(:[^\"]*)?\"" \
			&& echo "OK: $$model" \
			|| echo "MISSING: $$model — run 'make setup-llm'"; \
	done