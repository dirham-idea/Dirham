# Derham: AI Contract Lifecycle Management

[![CI](https://github.com/wailbentafat/Contract-Lifecycle-Management/actions/workflows/ci.yml/badge.svg)](https://github.com/wailbentafat/Contract-Lifecycle-Management/actions/workflows/ci.yml)

Derham takes a contract from **upload to decision**:

- It reads the document: DOCX, PDF, a scan, or pasted text.
- It segments the text into clauses and classifies the contract type.
- It checks the clauses against **your own policy library** and returns scored, cited findings.
- It gives your team a real review workflow: comments, @mentions, reviewer sign-off, a tamper-evident activity log, and conflict-safe editing.

The AI runs on a local model (Ollama) by default.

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

> **Laptop can't run a local LLM?** Use `make setup-lite` instead of `make setup`. It sets everything up except Ollama. Everything works except the AI features (treatment, compliance, suggestions, policy indexing). To get those back, point `OLLAMA_BASE_URL` in `.env` at a teammate's or GPU host's Ollama (`http://<ip>:11434`).

| Service | URL |
|---|---|
| Web app | http://localhost:3001 |
| API (Swagger) | http://localhost:8000/docs |
| MinIO console | http://localhost:9003 |
| Qdrant dashboard | http://localhost:6333/dashboard |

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
   ├─ Ollama       qwen3:14b · qwen2.5:7b · nomic-embed-text (on the host by default)
   └─ NVIDIA NIM   hosted OCR for scans
```

## Models: local Ollama or an external endpoint

Every agent is built with agno's `Ollama(id=…, host=OLLAMA_BASE_URL)`. You switch models by changing these `.env` values:

| Setting | Default | Used for |
|---|---|---|
| `OLLAMA_MODEL` | `qwen3:14b` | Clause extraction and compliance agents |
| `SUGGESTIONS_OLLAMA_MODEL` | `qwen2.5:7b` | Live clause suggestions, classifier |
| `OLLAMA_EMBED_MODEL` | `nomic-embed-text` | Policy embeddings. **Must be 768-dim.** Changing it means re-indexing policies. |
| `OLLAMA_BASE_URL` | `http://host.docker.internal:11434` | Where the models live |

- **Local (default):** `make llm-setup` installs Ollama on your machine and pulls the three models. The containers reach it through `host.docker.internal`. This also works on Linux, via `extra_hosts: host-gateway`, as long as Ollama listens on `0.0.0.0`.
- **Ollama in Docker:** set `OLLAMA_BASE_URL=http://ollama:11434`, run `make up-ollama`, then pull the models once with `docker exec derham-ollama ollama pull qwen3:14b` (repeat for the other two).
- **A remote GPU box:** run Ollama there with `OLLAMA_HOST=0.0.0.0` and set `OLLAMA_BASE_URL=http://<ip>:11434`.
- **Ollama Cloud:** set `OLLAMA_BASE_URL=https://ollama.com` and `OLLAMA_API_KEY=…`, and pick cloud model ids. Embeddings still need an endpoint that serves `nomic-embed-text`.
- **OpenAI, Groq, Anthropic and other providers:** the `LLM_PROVIDER` and `*_API_KEY` settings exist but are **not wired up yet**. A single model factory is planned in [#27](https://github.com/wailbentafat/Contract-Lifecycle-Management/issues/27) (PRD FR-AI-02).

## Repository layout

```
backend/        FastAPI app (app/api, app/services, app/models) + JetStream worker   → backend/AGENTS.md
frontend/       React SPA (src/routes, src/actions, src/components)                  → frontend/AGENTS.md
docs/PRD.md     Product requirements: the source of truth
scripts/        check.sh (CI), doctor.sh, llm.sh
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
