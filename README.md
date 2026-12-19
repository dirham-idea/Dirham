# Derham: AI Contract Lifecycle Management

[![CI](https://github.com/wailbentafat/Contract-Lifecycle-Management/actions/workflows/ci.yml/badge.svg)](https://github.com/wailbentafat/Contract-Lifecycle-Management/actions/workflows/ci.yml)

**🌐 Live demo: [derham.serveirc.com](https://derham.serveirc.com/)**

[![Derham teaser: upload a contract, see cited findings against your own policies, regenerate a risky clause, approve and sign (click to play)](frontend/public/videos/hero-teaser.jpg)](frontend/public/videos/hero-teaser.mp4)

<sub>▶ Click the cover to play the 22-second teaser.</sub>

Derham takes a contract from **upload to decision**:

- It reads the document: DOCX, PDF, a scan, or pasted text.
- It segments the text into clauses and classifies the contract type.
- It checks the clauses against **your own policy library** and returns scored, cited findings.
- It gives your team a real review workflow: comments, @mentions, reviewer sign-off, a tamper-evident activity log, and conflict-safe editing.

The AI runs on a local model (Ollama) by default, or on **NVIDIA Brev** — one GPU instance you control, serving Qwen3.8-27B-FP8 through vLLM — with automatic fallback to Ollama.

> 📄 **What we're building, and where we are:** [`docs/PRD.md`](docs/PRD.md) is the source of truth, with requirement IDs, status, known defects and the roadmap.
> 🤖 **Working with an AI agent?** Start from [`AGENTS.md`](AGENTS.md).

---

## Quick start

**Prerequisites:** Docker (with Compose v2), `make`, and ~16 GB RAM for the default local models. `uv`, `pnpm` and `gh` are optional (needed for `make check` and agent workflows).

```bash
git clone git@github.com:wailbentafat/Contract-Lifecycle-Management.git
cd Contract-Lifecycle-Management
make setup      # creates .env from .env.example, installs deps, installs Ollama + pulls models, runs doctor
make up         # starts the whole stack in Docker
make seed       # optional: load starter policies
```

> **Laptop can't run a local LLM?** Use `make setup-lite` instead of `make setup`. It installs Ollama's small embedding model (so policy indexing works) but skips the extraction/compliance models. To get the rest of the AI features back, either point `OLLAMA_BASE_URL` in `.env` at a teammate's or GPU host's Ollama (`http://<ip>:11434`), or run `make brev-env && make brev-tunnel` for the shared NVIDIA Brev instance below.

| Service | URL |
|---|---|
| Web app | http://localhost:3001 |
| API (Swagger) | http://localhost:8000/docs |
| MinIO console | http://localhost:9003 |
| Qdrant dashboard | http://localhost:6333/dashboard |

> **Running it locally from a production `.env`?** See [`docs/LOCAL_DEV.md`](docs/LOCAL_DEV.md) for the values to change, which LLM works on a laptop, and the embeddings gap.

Before you upload scanned documents, fill in `NVIDIA_NIM_API_KEY` (OCR) and a real `JWT_SECRET` in `.env`.

## Commands

Run `make help` for the full list.

| | |
|---|---|
| `make setup` | First-time setup (`.env`, deps, local models, doctor) |
| `make setup-lite` | Same, but without a local LLM (for light laptops) |
| `make up` / `make dev` | Start the dev stack with hot reload (`dev` also follows the backend and worker logs) |
| `make stop` / `make down` | Stop the containers / stop and remove them (data is kept) |
| `make logs s=worker` · `make ps` · `make shell s=backend` | Inspect the stack |
| `make prod` / `make prod-down` | Production stack: no bind mounts, nginx-served frontend build |
| `make check` | **The CI checks**: backend lint and import smoke test, frontend typecheck and build, compose config |
| `make test` | Backend pytest and frontend vitest |
| `make llm-setup` / `make llm-check` | Install and pull the Ollama models / verify they are ready |
| `make up-ollama` | Run Ollama as a container instead (Linux/GPU hosts) |
| `make brev-env` / `-up` / `-tunnel` / `-status` / `-smoke` / `-logs` / `-down` | NVIDIA Brev lifecycle — see "NVIDIA Brev" below |
| `make clean` / `make nuke` | Remove build caches / **delete all containers and data** (asks first) |

## Architecture

```
frontend  React 19 · Vite 7 · TanStack Router/Query · Tailwind v4 · shadcn/ui   :3001
   │ REST + SSE, httpOnly JWT cookies
backend   FastAPI · Beanie (MongoDB) · agno agents                                :8000
   ├─ MongoDB      contracts, users, orgs, jobs, activity, comments, approvals
   ├─ MinIO        original files
   ├─ Qdrant       policy clause embeddings (768-dim)
   ├─ NATS JetStream ─► worker (extraction + compliance jobs, one at a time)
   ├─ Ollama       qwen3:14b · qwen2.5:7b · bge-m3 (on the host by default; dense embeddings when Brev is off)
   ├─ NVIDIA Brev  optional primary LLM — Qwen3.8-27B-FP8 via vLLM, plus bge-m3 dense/sparse + reranker; falls back to Ollama
   └─ NVIDIA NIM   hosted OCR for scans
```

## Models: NVIDIA Brev, local Ollama, or another hosted endpoint

Every agent is built through `services/llm.py`'s `get_model(role, reasoning)` factory (PRD FR-AI-02). `LLM_PROVIDER` picks the backend: `ollama` (default) · `brev` · `openai-compatible` (Groq/vLLM/LM Studio/OpenRouter) · `openai` · `anthropic` · `google`. Embeddings always stay on local Ollama (`OLLAMA_EMBED_MODEL`, 768-dim) regardless of `LLM_PROVIDER`.

### NVIDIA Brev (recommended)

One GPU instance you control, serving **Qwen3.8-27B-FP8** through **vLLM** behind an OpenAI-compatible API — strict JSON-schema output, tool calling, and speculative decoding. Falls back to local Ollama automatically if the instance is unreachable (FR-AI-11).

**Whoever starts the GPU for a work session:**

```bash
brev login                      # once per machine
make brev-env                   # fills in the Brev keys in .env (never overwrites, never prints the key)
make brev-use p=brev            # LLM_PROVIDER=brev, recreates backend + worker
make brev-up                    # provisions the instance + tunnel + idle guard (BREV_PROFILE=a6000|a100|h100|l40s)
make brev-smoke                 # optional: live API checks + the EN/AR accuracy eval (spends credits)
make brev-down                  # deletes it when you're done (the idle guard does it after 30 min anyway)
```

**Teammates using that running instance** (you need to be in the Brev org — ask for a `brev invite` — and the session's `BREV_LLM_API_KEY` from whoever started it, shared out-of-band, never in git or chat):

```bash
brev login && make brev-env     # then paste the shared key over BREV_LLM_API_KEY in .env
make brev-use p=brev
make brev-tunnel                # host :8001 -> instance :8000 (LLM), :8002-8004 -> bge-m3 dense/sparse + reranker
make doctor                     # "Brev vLLM reachable" = you're on Brev; /health/llm shows active: "brev"
make policies-reindex           # once after upgrading to bge-m3: re-embed policies (DROP=1 also deletes the old 768-dim collection)
make jo-ingest                  # load the Journal Officiel corpus from backend/data/jo/*.jsonl (resumable; ARGS="--only fulltext_fr --limit 500" for a sample)
make jo-check                   # test queries against the loaded corpus
```

GPU profiles (`BREV_PROFILE`, never a multi-GPU type or over $3.30/hr — NFR-11):

| Profile | GPU | $/hr | Use it for |
|---|---|---|---|
| `a6000` | A6000 48 GB | 0.60–0.68 | Long integration-testing days |
| `a100` (default) | A100 80 GB | 1.62–1.80 | Daily demo prep, rehearsals |
| `h100` | H100 80 GB | 3.00–3.28 | The live demo slot only |
| `l40s` | L40S 48 GB | 2.23 | The team's long-running `derham-llm` (65k context next to the embedders) |

**Production (the VPS).** The deployed stack reaches the instance through a systemd SSH tunnel on the VPS, `derham-brev-tunnel.service` (key `/root/.ssh/brev_tunnel`), that forwards host `:8001` → instance `:8000` (LLM) and `:8002/:8003/:8004` → `:8010/:8011/:8012` (bge-m3 dense, sparse, reranker), the same ports as `make brev-tunnel`. ufw allows those four ports only from the Docker networks (`172.16.0.0/12`): vLLM checks the API key on `/v1` only, so `/pooling` and `/tokenize` must never be public. After re-creating the instance, update the unit's SSH port/host (`brev ls`/`~/.brev/ssh_config`), `systemctl restart derham-brev-tunnel`, and check `/api/health/llm` shows dense, sparse and reranker reachable.

Budget guardrails: an idle instance (`BREV_IDLE_MINUTES`, default 30) or one past `BREV_MAX_HOURS` (default 12) is deleted automatically; `make brev-status` shows the running total against `BREV_BUDGET_USD` (default $100 — enough for a 4-day to 1-week demo push on the default profiles, NFR-11). `make brev-smoke` runs the live API checks (auth, strict JSON schema, reasoning, tool calls, and the bge-m3 embedding/reranker checks: an Arabic clause must land closest to its French counterpart) and the EN/AR accuracy eval (`backend/scripts/brev_eval.py`) against the running stack. If Brev is unreachable, every agent falls back to local Ollama; with no fallback models pulled you get a typed error, never a fake result.

### Local Ollama

| Setting | Default | Used for |
|---|---|---|
| `OLLAMA_MODEL` | `qwen3:14b` | Clause extraction and compliance agents |
| `SUGGESTIONS_OLLAMA_MODEL` | `qwen2.5:7b` | Live clause suggestions, classifier |
| `OLLAMA_EMBED_MODEL` | `bge-m3` | Dense policy embeddings when Brev is off (1024-dim, the same model as on Brev). Changing it means `make policies-reindex`. |
| `OLLAMA_BASE_URL` | `http://host.docker.internal:11434` | Where the models live |

- **Local (default):** `make llm-setup` installs Ollama on your machine and pulls the three models. The containers reach it through `host.docker.internal`. This also works on Linux, via `extra_hosts: host-gateway`, as long as Ollama listens on `0.0.0.0`.
- **Ollama in Docker:** set `OLLAMA_BASE_URL=http://ollama:11434`, run `make up-ollama`, then pull the models once with `docker exec derham-ollama ollama pull qwen3:14b` (repeat for the other two).
- **A remote GPU box:** run Ollama there with `OLLAMA_HOST=0.0.0.0` and set `OLLAMA_BASE_URL=http://<ip>:11434`.
- **Ollama Cloud:** set `OLLAMA_BASE_URL=https://ollama.com` and `OLLAMA_API_KEY=…`, and pick cloud model ids. Embeddings still need an endpoint that serves `bge-m3`.

### Other hosted providers

OpenAI, Groq (`openai-compatible`), Anthropic and Google are wired through the same factory — set `LLM_PROVIDER` and that provider's `*_API_KEY`/`*_MODEL` in `.env`. `LLM_FALLBACK_PROVIDER=ollama` (default) applies to every non-Ollama provider, not just Brev.

## AI Chat: a real agent, not another agno pipeline

The `/ai-chat` page is backed by [Hermes Agent](https://hermes-agent.nousresearch.com/) (self-hosted, MIT-licensed), run as its own optional service and reached only through the backend's own permission-enforcing MCP bridge — Hermes itself never has unscoped access to your data, and nothing it "remembers" carries between chat sessions.

```bash
make hermes-env     # fills in .env: generates HERMES_API_KEY, never prints it
make hermes-up       # renders Hermes's config.yaml (matching your LLM_PROVIDER) and starts it
make up               # start the app stack — /health/llm reports Hermes reachability
# ... chat away at /ai-chat ...
make hermes-down     # stop it when you're done
```

Out of scope: Hermes's messaging-platform gateways (Telegram/Discord/Slack/…), image generation/TTS, and persisting chat history beyond the current session.

## Repository layout

```
backend/        FastAPI app (app/api, app/services, app/models) + JetStream worker   → backend/AGENTS.md
frontend/       React SPA (src/routes, src/actions, src/components)                  → frontend/AGENTS.md
docs/PRD.md     Product requirements: the source of truth
scripts/        check.sh (CI), doctor.sh, llm.sh, brev.sh (NVIDIA Brev lifecycle)
.agents/skills/   Shared AI-agent skills (Claude via .claude/skills, Codex, Cursor, Copilot)
.agents/commands/ Shared slash commands (/implement-issue, /review-pr), exposed to Claude via .claude/commands
.github/        CI workflow
```

## Contributing

1. Pick a **ready** issue: `gh issue list --state open --search "-is:blocked"`. Blocked issues show their blockers on GitHub. Issues are the only progress tracker; the PRD (§13) sets the milestone order.
2. Branch `<type>/<issue>-<slug>`. Commit one-line [Conventional Commits](https://www.conventionalcommits.org/), e.g. `fix(ai): … (#27)`.
3. Run `make check` before pushing. Open a PR to `main` with `Closes #n` and the PRD IDs you implement.

**With an AI agent:** any agent that reads `AGENTS.md` works. Run `/implement-issue <n>` in Claude Code. Other agents can follow `.agents/commands/implement-issue.md` directly ("follow .agents/commands/implement-issue.md for issue 27"). It reads the PRD and the issue, branches, implements in small commits, and opens the PR. Then `/review-pr <pr>` checks it against the issue, pushes one-line fix commits for any small gaps to the PR branch, and waits for CI. Once CI is green, it merges and cleans up the PR, issue and branches. To restore or refresh the shared skills, run `npx skills experimental_install`.

## Security

- Secrets live only in `.env`, which is gitignored. `.env.example` is the template.
- Report vulnerabilities privately to the maintainers rather than in a public issue.
