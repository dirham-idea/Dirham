# Derham — monorepo commands. Run `make` (or `make help`) to list everything.
SHELL := /bin/bash
.DEFAULT_GOAL := help

DC      := docker compose -f docker-compose.yml
DC_PROD := docker compose -f docker-compose.yml -f docker-compose.prod.yml
# `s` = optional service filter, e.g. `make logs s=worker`
s ?=

.PHONY: help setup setup-lite install doctor llm-setup llm-check \
        dev up up-ollama stop down restart build logs ps shell seed seed-demo unseed-demo \
        backfill-stage-state policies-reindex jo-ingest jo-check law-import law-check \
        prod prod-down prod-logs \
        check check-backend check-frontend check-lawyer lint format test \
        clean nuke setup-llm check-llm \
        brev-env brev-use brev-up brev-tunnel brev-status brev-smoke brev-logs brev-down \
        hermes-env hermes-up hermes-status hermes-logs hermes-down

help: ## Show this help
	@awk 'BEGIN{FS=":.*## "} /^##@/{printf "\n\033[1m%s\033[0m\n",substr($$0,5)} /^[a-zA-Z_-]+:.*## /{printf "  \033[36m%-15s\033[0m %s\n",$$1,$$2}' $(MAKEFILE_LIST)

##@ Setup
setup: ## First-time setup: create .env, install deps, pull local models, run doctor
	@test -f .env || { cp .env.example .env && echo "Created .env from .env.example — fill in secrets (NVIDIA_NIM_API_KEY, JWT_SECRET)"; }
	@$(MAKE) --no-print-directory install
	@$(MAKE) --no-print-directory llm-setup
	@$(MAKE) --no-print-directory doctor

setup-lite: ## First-time setup WITHOUT a local LLM (light laptops): .env, deps, Docker images, doctor
	@test -f .env || { cp .env.example .env && echo "Created .env from .env.example — fill in secrets (NVIDIA_NIM_API_KEY, JWT_SECRET)"; }
	@$(MAKE) --no-print-directory install
	$(DC) pull --ignore-buildable --quiet
	$(DC) build
	@EMBED_ONLY=1 ./scripts/llm.sh setup
	@SKIP_LLM=1 ./scripts/doctor.sh
	@echo ""
	@echo "Lite setup done — run 'make up'. Everything works except AI features (treatment, compliance, suggestions, policy indexing)."
	@echo "To enable them without a local model, set OLLAMA_BASE_URL in .env to a teammate's/GPU host Ollama (http://<ip>:11434)."
	@echo "Or run 'make brev-env && make brev-tunnel' for AI features via the shared NVIDIA Brev instance."

install: ## Install backend (uv) + frontend (pnpm) deps on the host (editor/CI parity)
	cd backend && uv sync --extra dev
	cd frontend && pnpm install --frozen-lockfile

doctor: ## Check tools, .env keys and local LLM readiness
	@./scripts/doctor.sh

llm-setup: ## Install Ollama on the host and pull the models from .env
	@./scripts/llm.sh setup

llm-check: ## Verify host Ollama is running and required models are pulled
	@./scripts/llm.sh check

##@ Development (hot reload)
dev: up ## Start the full dev stack and follow backend/worker logs
	$(DC) logs -f backend worker

up: ## Start the dev stack in the background (web :3001, api :8000)
	$(DC) up -d --build
	@echo "→ web http://localhost:3001  api http://localhost:8000/docs  minio http://localhost:9003  qdrant http://localhost:6333/dashboard"

up-ollama: ## Dev stack + Ollama as a container (Linux/GPU hosts; set OLLAMA_BASE_URL=http://ollama:11434)
	$(DC) --profile ollama up -d --build

stop: ## Stop containers, keep them (fast resume with `make up`)
	$(DC) --profile ollama stop

down: ## Stop and remove containers (volumes/data kept)
	$(DC) --profile ollama down --remove-orphans

restart: ## Restart services (s=backend to restart one)
	$(DC) restart $(s)

build: ## Rebuild images
	$(DC) build $(s)

logs: ## Follow logs (s=worker for one service)
	$(DC) logs -f --tail=200 $(s)

ps: ## Show service status
	$(DC) ps

shell: ## Shell into a service (default backend; s=worker)
	$(DC) exec $(or $(strip $(s)),backend) sh

seed: ## Seed starter policies (stack must be up)
	$(DC) exec backend uv run python scripts/seed_policies.py

seed-demo: ## DEMO DATA: seed the Batimed chantier (L2) for an existing account. email=you@example.com
	$(DC) exec backend uv run python scripts/seed_demo.py --email $(email)

unseed-demo: ## Remove every document seed-demo wrote
	$(DC) exec backend uv run python scripts/seed_demo.py --remove

policies-reindex: ## Re-embed every policy with bge-m3 (stack + embedder up). DROP=1 also deletes the old template_clauses_1
	$(DC) exec backend uv run python scripts/reindex_policies.py $(if $(DROP),--drop-legacy,)

law-import: ## Import law source files into Neo4j + Qdrant (idempotent). f=app/law_corpus/dz/loi-18-07.yaml (default: every file)
	$(DC) exec backend sh -c 'uv run python scripts/law_import.py $(or $(f),app/law_corpus/dz/*.yaml)'

law-check: ## Validate law source files without importing
	$(DC) exec backend sh -c 'uv run python scripts/law_import.py --check $(or $(f),app/law_corpus/dz/*.yaml)'

jo-ingest: ## Load the Journal Officiel corpus (JSONL in backend/data/jo/) into Qdrant; resumable. ARGS="--only fulltext_fr --limit 500"
	$(DC) exec backend uv run python scripts/jo_ingest.py $(ARGS)

jo-check: ## Run the Journal Officiel test queries against the loaded corpus
	$(DC) exec backend uv run python scripts/jo_ingest.py --check

backfill-stage-state: ## One-time: backfill extraction/compliance state on pre-#50 contracts (stack must be up)
	$(DC) exec backend uv run python scripts/backfill_stage_state.py

##@ Production
prod: ## Build and start the production stack (no bind mounts, nginx frontend on :3001)
	$(DC_PROD) up -d --build

prod-down: ## Stop the production stack
	$(DC_PROD) down --remove-orphans

prod-logs: ## Follow production logs
	$(DC_PROD) logs -f --tail=200 $(s)

##@ Quality
check: ## Run the exact checks CI runs (backend + frontend + compose)
	@./scripts/check.sh all

check-backend: ## CI checks for the backend only
	@./scripts/check.sh backend

check-frontend: ## CI checks for the frontend only
	@./scripts/check.sh frontend

check-lawyer: ## CI checks for the lawyer app (Dirham Avocat) only
	@./scripts/check.sh lawyer

lint: ## Full ruff lint on the backend (informational, broader than CI)
	cd backend && uvx ruff check app scripts

format: ## Format backend with ruff
	cd backend && uvx ruff format app scripts

test: ## Backend unit + integration tests (starts a disposable MongoDB; no LLM needed)
	@./scripts/test.sh -q

##@ NVIDIA Brev (primary LLM backend — see AGENTS.md "Model layer" and README)
brev-env: ## Fill in local .env with the Brev keys (idempotent, never overwrites, never prints secrets)
	@./scripts/brev.sh env

brev-use: ## Switch LLM_PROVIDER in .env and recreate backend/worker: make brev-use p=brev|ollama
	@./scripts/brev.sh use $(p)

brev-up: ## Provision (or reuse) the vLLM GPU instance + tunnel + idle guard. BREV_PROFILE=a6000|a100|h100
	@./scripts/brev.sh up

brev-tunnel: ## Open the SSH tunnel to the instance (host :8001 -> instance :8000)
	@./scripts/brev.sh tunnel

brev-status: ## Instance, uptime, $/hr, ledger total vs budget, /v1/models + /metrics
	@./scripts/brev.sh status

brev-smoke: ## Live API checks + feature/accuracy eval against the running stack (spends credits; not CI)
	@./scripts/brev.sh smoke

brev-logs: ## Tail the vLLM container logs on the instance
	@./scripts/brev.sh logs

brev-down: ## Delete the instance (asks first), stop tunnel + guard, record cost in the local ledger
	@./scripts/brev.sh down

##@ Real AI Legal Assistant (Hermes Agent + MCP bridge — see AGENTS.md "AI Chat")
hermes-env: ## Fill in local .env with the Hermes keys (idempotent, never overwrites, never prints secrets)
	@./scripts/hermes.sh env

hermes-up: ## Render Hermes's config.yaml (matching this repo's LLM_PROVIDER) and start the hermes service
	@./scripts/hermes.sh up

hermes-status: ## Container status + /v1/models reachability
	@./scripts/hermes.sh status

hermes-logs: ## Tail the Hermes container logs
	@./scripts/hermes.sh logs

hermes-down: ## Stop the hermes service
	@./scripts/hermes.sh down

##@ Cleanup
clean: ## Remove build artifacts and caches (keeps containers and data)
	rm -rf frontend/dist frontend/node_modules/.vite backend/.pytest_cache backend/.ruff_cache
	find backend -name __pycache__ -type d -prune -exec rm -rf {} +

nuke: ## DESTRUCTIVE: remove containers, volumes (all data) and local images
	@read -p "Delete ALL containers, volumes and data? [y/N] " a && [ "$$a" = y ]
	$(DC) --profile ollama down -v --rmi local --remove-orphans

# Backwards-compatible aliases
setup-llm: llm-setup
check-llm: llm-check
