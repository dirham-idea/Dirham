# AGENTS.md — Derham (Contract Lifecycle Management)

Instructions for AI coding agents. This file is read by Codex, Cursor and Copilot directly, and by Claude Code through the `CLAUDE.md` pointer file. The nearest nested file adds to it: [`backend/AGENTS.md`](backend/AGENTS.md) and [`frontend/AGENTS.md`](frontend/AGENTS.md).

## Where we are headed (read first)

1. **[`docs/PRD.md`](docs/PRD.md) is the source of truth.** It holds every requirement with a stable ID (`FR-AI-04`, `NFR-01` …), its status (✅ 🟡 🔲 ⛔), acceptance criteria, non-goals (§4), verified defects (§13) and the roadmap (§14).
2. **GitHub issues come second.** They elaborate a PRD requirement: `gh issue view <n> --comments`. If an issue conflicts with the PRD, follow the PRD, and say so in your PR.
3. **Current priority:** M1 "Truthful AI" (#27), then M2 tenancy + treatment status (#50 backend, then #51 UI), then M3 safe clause edits (#26). See PRD §14.
4. **When you ship behavior**, update the matching PRD row (status plus issue/PR link) and add a PRD changelog line in the same PR.

**To implement an issue end to end, run the `/implement-issue <n>` command.** It lives in `.agents/commands/implement-issue.md` (Claude Code reads it through the `.claude/commands` symlink). Agents without slash commands can open that file and follow it.

## Project map

```
backend/            FastAPI + Beanie (MongoDB) + agno agents — see backend/AGENTS.md
  app/api/          routers (one per domain), mounted in app/main.py
  app/services/     business logic + AI agents (segmenter, compliance_check, suggestions, embedding, extractor)
  app/models/       Beanie documents   app/dto/  request/response schemas
  app/worker.py     NATS JetStream consumer: runs extraction/compliance jobs, 1 at a time
frontend/           React 19 + Vite 7 + TanStack Router/Query + Tailwind v4 + shadcn/ui — see frontend/AGENTS.md
  DESIGN.md         the design system (tokens, components, states, motion, a11y, voice): read before any UI work
docs/PRD.md         product requirements (source of truth)
scripts/            check.sh (CI), doctor.sh, llm.sh — called by the Makefile
docker-compose.yml  dev stack · docker-compose.prod.yml = prod overrides
.agents/skills/     shared agent skills (installed via `npx skills`, pinned in skills-lock.json)
.agents/commands/   shared slash commands (implement-issue); .claude/{skills,commands} are symlinks here
```

## Commands (run from the repo root)

| Task | Command |
|---|---|
| First-time setup (`.env`, deps, local models, doctor) | `make setup` |
| Same, without a local LLM (light laptops; AI features off) | `make setup-lite` |
| Start the dev stack (hot reload) · follow logs | `make up` · `make dev` / `make logs s=worker` |
| Stop · remove containers (data kept) | `make stop` · `make down` |
| Production stack | `make prod` / `make prod-down` |
| **Checks CI runs (must pass before any PR)** | `make check` (or `make check-backend`, `make check-frontend`) |
| Backend unit + integration tests (disposable MongoDB, no LLM) | `make test` |
| Local LLM ready? | `make llm-check` (install/pull: `make llm-setup`) |
| Seed starter policies | `make seed` |
| Everything | `make help` |

URLs: web http://localhost:3001 · API docs http://localhost:8000/docs · MinIO http://localhost:9003 · Qdrant http://localhost:6333/dashboard.

## Model layer (how the AI is wired today)

- Every agent is built via `services/llm.py`'s `get_model(role)` factory (PRD FR-AI-02, #27) — never construct `Ollama(...)`/`OpenAIChat(...)`/etc. directly in an agent file. `role="primary"` (extraction, compliance) vs `role="fast"` (suggestions, classifier) only changes which Ollama model id is picked; hosted providers use one configured model for both. Embeddings call `ollama.Client.embeddings` directly (`services/embedding.py`, 768-dim, Qdrant collection `template_clauses_1`) — always Ollama, regardless of `LLM_PROVIDER`.
- `LLM_PROVIDER ∈ {ollama, openai-compatible, openai, anthropic, google}`. `openai-compatible` covers Groq/vLLM/LM Studio/OpenRouter via `GROQ_API_KEY`/`GROQ_MODEL`/`GROQ_BASE_URL`.
- Env settings:
  - `OLLAMA_MODEL`: extraction and compliance. Default `qwen3:14b`.
  - `SUGGESTIONS_OLLAMA_MODEL`: suggestions and the classifier. Default `qwen2.5:7b`.
  - `OLLAMA_EMBED_MODEL`: default `nomic-embed-text`.
  - `OLLAMA_BASE_URL`: default is the host's Ollama at `host.docker.internal:11434`. Point it at a remote GPU box, or at `https://ollama.com` plus `OLLAMA_API_KEY` for Ollama Cloud.
- A raw/failed/timed-out agent call raises `LLMUnavailable`/`LLMTimeout`/`LLMInvalidOutput` (`app/exceptions.py`, FR-AI-04) — use `services.llm.classify_llm_error(e)` to map a caught exception to one of these rather than swallowing it.
- `GET /health/llm` (`api/health.py`) reports provider/model/embed-model reachability plus Qdrant (FR-AI-05).
- Streaming suggestions (`/suggestions/generate/stream`) still requires `LLM_PROVIDER=ollama` — it talks to the raw `ollama` client directly for NDJSON, bypassing the factory.
- OCR for scans is hosted NVIDIA NIM (`NVIDIA_NIM_API_KEY`).

## Conventions

- **Commits:** one-line [Conventional Commits](https://www.conventionalcommits.org/): `type(scope): imperative subject`.
  - Types: `feat fix refactor perf test docs build ci chore`.
  - Scopes: `backend frontend worker ai pipeline policy collab infra agents prd`.
  - Reference the issue where there is one: `fix(ai): fail loudly when an agent errors (#27)`.
  - No body, no `Co-Authored-By` trailer. One commit per logical step.
- **Branches:** `<type>/<issue>-<kebab-slug>`, e.g. `fix/27-truthful-ai-agents`. PRs target `main`.
- **PR title:** a conventional commit. Body: `Closes #n`, the PRD IDs it implements, a summary, and a test plan.
- **Package managers:** backend uses `uv` only (`uv add <pkg>`). Frontend uses `pnpm` only (`pnpm add <pkg>`). Never commit `package-lock.json` or `requirements.txt`.
- **Match the surrounding code** in naming, comment density and idiom. Comments explain *why*, as the existing ones do.

## Boundaries

**Always**
- Run `make check` and `make test` before every commit that touches code.
- Ship unit and/or integration tests (`backend/tests/`) with every backend change, wherever the code is deterministic. Never test LLM-dependent behavior (agent output, prompts, embeddings); stub agents at their boundary instead.
- Keep business `status` (`draft/under_review/approved/rejected/signed`) separate from pipeline state (`processing_failed`, job status).
- Scope every query by `org_id`, and enforce roles on the server (`require_contract_role`).
- Put long AI work in a JetStream job (`services/jobs.py` + `worker.py`), never inline in a request.

**Ask first**
- New runtime dependencies.
- Schema changes that need a migration of existing Mongo documents.
- Changing the embedding model or dimension (that means recreating the Qdrant collection).
- Deleting modules listed as dead code in PRD D-7.

**Never**
- Commit `.env` or any secret. Only `.env.example` is tracked. Never print resolved env or config values.
- Make an AI or infrastructure failure look like success: no `score=1.0`, empty findings or suggestions, or `rejected` on error (PRD NFR-01).
- Show fake data as real (the fake blockchain history was removed in #46; keep it removed).
- Build anything listed in PRD §4 Non-goals.
- Add frontend tests (no vitest/Playwright files under `frontend/`).
- Push directly to `main` from `implement-issue`, force-push shared branches, or hand-edit `frontend/src/routeTree.gen.ts`.

## Skills available (`.agents/skills/`)

Load the ones that match the task:

- **Backend:** `fastapi`, `uv-package-manager`, `python-testing-patterns`, `mongodb-schema-design`, `mongodb-query-optimizer`, `qdrant-clients-sdk`
- **Frontend:** `vercel-react-best-practices`, `vercel-composition-patterns`, `tanstack-query-best-practices`, `tanstack-router-best-practices`, `shadcn`, `tailwind-design-system`, `frontend-design`, `web-design-guidelines`
- **Process:** `writing-plans`, `test-driven-development`, `systematic-debugging`, `verification-before-completion`, `conventional-commit`, `pr-writer`, `security-review`
- **Infra:** `multi-stage-dockerfile`, `github-actions-templates`
- **Meta:** `find-skills`, `skill-creator`

Restore or refresh the skills with `npx skills experimental_install`, or `npx skills update -p`.
