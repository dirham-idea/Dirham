# Dirham (Derham): legal AI for contracts under Algerian law

**🌐 Live: [derham.164-68-103-224.sslip.io](https://derham.164-68-103-224.sslip.io)**

[![Derham teaser: upload a contract, see cited findings, regenerate a risky clause, approve and sign (click to play)](frontend/public/videos/hero-teaser.jpg)](frontend/public/videos/hero-teaser.mp4)

<sub>▶ Click the cover to play the 22-second teaser.</sub>

Dirham reads a contract, checks every clause against **Algerian law** and **your own company policies**, and quotes the exact article behind each problem, in French and Arabic. It never invents a citation. The whole stack, AI model included, runs on infrastructure you control, so contracts never leave the building.

**Upload. Understand. Decide.**

1. **Upload** a PDF, a Word file, a scan, or pasted text.
2. **Understand:** the contract is split into its own numbered clauses. Every risk is scored against your policies and the law in force, with the article quoted word for word.
3. **Decide:** fix clauses through a reviewed diff, co-edit live, comment, then one approver signs. Every action goes into a tamper-evident log.

---

## Contents

- [What it does](#what-it-does)
- [Why the answers can be trusted](#why-the-answers-can-be-trusted)
- [Stack](#stack)
- [Architecture](#architecture)
- [How a compliance check works](#how-a-compliance-check-works)
- [The law library](#the-law-library)
- [AI models](#ai-models)
- [Quick start](#quick-start)
- [Commands](#commands)
- [Deployment](#deployment)
- [Repository layout](#repository-layout)
- [Contributing](#contributing)
- [Security](#security)

## What it does

| Feature | What you get |
|---|---|
| **Clause extraction** | The contract is split on its own numbering (Article N, المادة, 1.1, Roman numerals). A clause's text is always a slice of the original, never retyped by a model. |
| **Compliance check** | Findings scored by severity, each citing the clause, the policy and the law article it relies on. |
| **Law by domain** | Each clause is routed to the specialists for its field of law (civil, labour, commercial, data, procurement), and each specialist reads only its own articles. |
| **Policy library** | Your company rules plus a shared starter library. Teammates share policies, and **Find policies** drafts new ones from official sites (joradp.dz, gov.dz) only. |
| **Clause rewrite** | The AI proposes compliant wording as a diff. Nothing changes until a person confirms it. |
| **Law chat** | Ask questions about the law or your contracts. Answers cite their sources. It uses tools that run with your own permissions. |
| **Drafting** | Write a contract from a template, with clause suggestions as you type. |
| **Review rounds** | When a counterparty sends a new version, Dirham shows what it fixed, kept, broke or slipped in. |
| **Collaboration** | Live co-editing (CRDT), comments, @mentions, an assigned approver, a drawn or typed signature, and a hash-chained activity log. |
| **Projects** | Group the contracts of one job site or deal. |
| **Scans** | OCR for scanned documents, in Arabic and French. |

## Why the answers can be trusted

- **Every citation is checked in code.** A finding keeps a law reference only if that article was given to the model for that clause and the quote really appears in the article's French or Arabic text. Anything else is dropped and counted.
- **Numeric limits are enforced by rules, not by the model.** Durations and caps declared on law articles (for example a maximum trial period) are compared with the contract in code, before any AI runs.
- **Failures look like failures.** A model that is down, slow or returns garbage produces an error and a Retry button. It never produces an empty result or a "compliant" score.
- **Amended and repealed articles are handled.** The law is stored as a graph, so a repealed article is never cited and an amended one is swapped for its current version.
- **A person decides.** Findings are decision support for a lawyer. Approval and signature are always human actions.

## Stack

| Layer | Technology | Role |
|---|---|---|
| **Frontend** | React 19, Vite 7, TypeScript, TanStack Router + Query, Tailwind v4, shadcn/ui, Yjs, Phosphor icons | Single-page app, installable as a PWA |
| **Backend** | Python 3.11, FastAPI, Beanie (MongoDB ODM), agno (agents) | REST API, live progress over SSE, httpOnly JWT cookie auth |
| **Jobs** | NATS JetStream + a separate worker process | Extraction, compliance and policy discovery run as jobs, never inside a request |
| **Database** | MongoDB | Contracts, clauses, findings, users, orgs, jobs, comments, approvals, activity log |
| **Vector search** | Qdrant | Hybrid search (dense + sparse) over policies, law articles and the Journal Officiel corpus |
| **Law graph** | Neo4j 5 | Laws, articles, amendments, repeals, cross-references, domains, and which findings cite which article |
| **Files** | MinIO (S3-compatible) | Original uploads and exports |
| **LLM** | Qwen3.8-27B (FP8), served by vLLM on an NVIDIA GPU (NVIDIA Brev) | Extraction fallback, compliance, legal reasoning, rewrites, chat. OpenAI-compatible API with strict JSON output and tool calls |
| **Embeddings** | bge-m3 (dense 1024-d + sparse) + bge-reranker-v2-m3 | Multilingual retrieval: an Arabic clause lands next to its French counterpart |
| **Speech** | Whisper large-v3-turbo (vLLM) | Voice notes to text |
| **OCR** | NVIDIA NIM (hosted) | Scanned PDFs and photos |
| **Fallback LLM** | Ollama (qwen3:14b, qwen2.5:7b, bge-m3) | Local development, and automatic fallback when the GPU is unreachable |
| **Hosting** | Docker Compose on a Linux VPS, Caddy (HTTPS), systemd SSH tunnel to the GPU | One `docker compose` stack; the GPU is reached over a private tunnel |
| **CI/CD** | GitHub Actions → GHCR images → SSH deploy | `make check` + `make test` on every PR; every push to `main` deploys |

## Architecture

```mermaid
flowchart LR
    U[Browser / PWA] -->|HTTPS| C[Caddy]
    C --> F[Frontend<br/>React SPA, nginx]
    C -->|/api| B[Backend<br/>FastAPI]
    B -->|publish job| N[(NATS JetStream)]
    N --> W[Worker<br/>extraction · compliance · discovery]
    B & W --> M[(MongoDB)]
    B & W --> Q[(Qdrant)]
    B & W --> G[(Neo4j<br/>law graph)]
    B & W --> S[(MinIO)]
    B & W -->|SSH tunnel| GPU
    subgraph GPU [NVIDIA Brev GPU instance]
        L[vLLM · Qwen3.8-27B]
        E[bge-m3 dense / sparse]
        R[bge-reranker-v2-m3]
        A[Whisper]
    end
    W -->|scans| O[NVIDIA NIM OCR]
```

- The **backend** answers requests and enforces access: every query is scoped to the caller's organization, and roles are checked on the server.
- Long AI work is published to **JetStream** and run by the **worker**, one job at a time. The page follows its progress live.
- The backend and worker reach the GPU through the tunnel only. The embedding and reranker endpoints are never exposed publicly.

## How a compliance check works

1. **Load** the contract's clauses (extracted earlier by the segmenter).
2. **Route** each clause to its fields of law, then **retrieve** for each one: hybrid search (dense + sparse, fused with RRF), reranked, keeping only hits above a relevance threshold.
3. **Resolve the law on the graph:** each retrieved article is swapped for its current version, repealed ones are dropped, and cross-referenced articles are added.
4. **Check numeric limits in code** against the limits declared on those articles.
5. **Legal review per domain:** for each clause, a reasoning agent sees only the articles retrieved for it and answers `void`, `reducible_by_judge`, `missing_mandatory`, `deviation_allowed` or `ok`. A checklist agent looks for each mandatory element. Both run side by side.
6. **Policy and financial review:** the compliance and tariff agents compare the clauses with the policies selected for the check.
7. **Verify** every citation (law and policy), keep only grounded findings, then score, recommend and write a summary. Law findings carry their explanation and fix in Arabic as well.

Model "thinking" is capped per call (`BREV_THINKING_BUDGET_*`), so one slow call can't stall the whole check.

## The law library

One YAML file per law in [`backend/app/law_corpus/dz/`](backend/app/law_corpus/dz/), with article text copied from the Journal Officiel, never generated:

| Law | Field | Articles |
|---|---|---|
| Loi 90-11, relations de travail | Labour | 152 |
| Loi 18-07, protection des données à caractère personnel | Data | 80 |
| Loi 23-12, règles générales des marchés publics | Procurement | 113 |
| Décret présidentiel 15-247, marchés publics | Procurement | 219 |

Each file carries a review status (`draft` → `machine_verified` → `reviewed`); all four are still `draft`, i.e. not yet reviewed by a lawyer. `make law-check` validates the files. `make law-import` writes them to Neo4j and Qdrant, idempotently. The full Journal Officiel corpus can also be loaded for search (`make jo-ingest`).

## AI models

Every agent gets its model from one factory, `backend/app/services/llm.py`. `LLM_PROVIDER` picks the backend: `brev` (primary) · `ollama` · `openai-compatible` (Groq, vLLM, LM Studio, OpenRouter) · `openai` · `anthropic` · `google`. When the primary is unreachable, calls fall back to Ollama automatically (`LLM_FALLBACK_PROVIDER`). If that is down too, you get a typed error, never a made-up result.

**NVIDIA Brev** runs one GPU instance we control:

| Service on the instance | Port | Tunnel port on the host |
|---|---|---|
| vLLM: Qwen3.8-27B-FP8 (MTP speculative decoding, tool calls, strict JSON) | 8000 | 8001 |
| bge-m3 dense embeddings | 8010 | 8002 |
| bge-m3 sparse embeddings | 8011 | 8003 |
| bge-reranker-v2-m3 | 8012 | 8004 |
| Whisper large-v3-turbo | 8013 | 8005 |

```bash
brev login                 # once per machine
make brev-env              # fill the Brev keys in .env (never overwrites, never prints them)
make brev-use p=brev       # LLM_PROVIDER=brev, recreate backend + worker
make brev-up               # provision the instance + tunnel + idle guard (BREV_PROFILE=a6000|a100|h100)
make brev-status           # uptime, $/hr, spend against BREV_BUDGET_USD
make brev-down             # delete it when you're done
```

Each call site sets its own reasoning level (`LLM_REASONING_*`: `off|low|medium|xhigh`). Budget guardrails: an idle-minutes and max-hours watchdog, plus a local spend ledger checked against `BREV_BUDGET_USD`. GPU profiles are capped at one GPU and $3.30/hr.

**Local Ollama** (development, or the fallback): `make llm-setup` installs it and pulls `qwen3:14b`, `qwen2.5:7b` and `bge-m3`. Use `make setup-lite` on a laptop that can't run an LLM.

## Quick start

**Prerequisites:** Docker with Compose v2, `make`, and about 16 GB RAM for the local models (or a Brev instance). `uv`, `pnpm` and `gh` are needed for the checks and the agent workflows.

```bash
git clone git@github.com:dirham-idea/Dirham.git
cd Dirham
make setup        # .env from .env.example, deps, local models, doctor
make up           # start the whole stack in Docker
make seed         # load the starter policies
make law-import   # load the law library into Neo4j + Qdrant
```

| Service | URL |
|---|---|
| Web app | http://localhost:3001 |
| API (Swagger) | http://localhost:8000/docs |
| MinIO console | http://localhost:9003 |
| Qdrant dashboard | http://localhost:6333/dashboard |
| Neo4j Browser | http://localhost:7474 (user `neo4j`, password `NEO4J_PASSWORD`) |

Before uploading scans, set `NVIDIA_NIM_API_KEY` (OCR) and a real `JWT_SECRET` in `.env`.

## Commands

Run `make help` for the full list.

| Command | What it does |
|---|---|
| `make setup` / `make setup-lite` | First-time setup, with or without a local LLM |
| `make up` / `make dev` | Start the dev stack (hot reload); `dev` also follows backend and worker logs |
| `make stop` / `make down` | Stop the containers / stop and remove them (data is kept) |
| `make logs s=worker` · `make ps` · `make shell s=backend` | Inspect the stack |
| `make check` | **What CI runs:** backend lint + import smoke test, frontend typecheck + build, compose config |
| `make test` | Backend unit + integration tests (disposable MongoDB, no LLM needed) |
| `make seed` · `make seed-demo email=…` · `make unseed-demo` | Starter policies · the scripted demo project · remove the demo data |
| `make law-check` · `make law-import` | Validate / import the law library |
| `make jo-ingest` · `make jo-check` | Load / query the Journal Officiel corpus |
| `make policies-reindex` | Re-embed every policy |
| `make brev-*` | NVIDIA Brev lifecycle (see [AI models](#ai-models)) |
| `make prod` / `make prod-down` | Production stack locally (no bind mounts, nginx frontend) |
| `make clean` / `make nuke` | Remove caches / **delete all containers and data** (asks first) |

## Deployment

Production runs on a Linux VPS with Docker Compose (`docker-compose.yml` + `docker-compose.prod.yml` + `docker-compose.deploy.yml`). Caddy terminates HTTPS.

- **Automatic:** every push to `main` runs [`cd.yml`](.github/workflows/cd.yml). It builds the backend and frontend images, pushes them to GHCR tagged with the commit SHA, then runs [`scripts/deploy.sh`](scripts/deploy.sh) on the VPS over SSH: pull, restart, then health checks on the API, the frontend and the public HTTPS address.
- **By hand**, when Actions is unavailable: build the two images on the VPS with the same tags, then run the same `docker compose … up -d` and health checks as `deploy.sh`.
- **GPU link:** the VPS reaches the Brev instance through a systemd SSH tunnel, `derham-brev-tunnel.service`, which forwards host ports 8001–8005 to the instance (see the table above). ufw allows those ports only from the Docker networks. After re-creating the instance, point the unit at its new SSH port, restart it, and check that `/api/health/llm` reports the LLM, embeddings and reranker as reachable.
- **Health:** `GET /api/health/llm` reports the active provider, primary/fallback reachability, the embedding and reranker endpoints, Qdrant and the law graph (never a key).

## Repository layout

```
backend/            FastAPI app + JetStream worker                         → backend/AGENTS.md
  app/api/          one router per domain
  app/services/     business logic and AI agents (segmenter, compliance, legal reasoning, retrieval, chat…)
  app/models/       Beanie documents        app/dto/  request/response schemas
  app/law_corpus/   law source files (one YAML per law) + domains.yaml
  scripts/          seed, law import, Journal Officiel ingest, demo data
  tests/            unit + integration tests
frontend/           React SPA (src/routes, src/actions, src/components)   → frontend/AGENTS.md
  DESIGN.md         the design system: read it before any UI change
lawyer/             Dirham Avocat, the lawyer's phone app (a separate product)
scripts/            check.sh (CI), doctor.sh, llm.sh, brev.sh, deploy.sh
docker-compose*.yml dev stack, production overrides, deploy images
.agents/            shared AI-agent skills and slash commands (exposed to Claude Code via .claude/)
.github/workflows/  ci.yml, cd.yml
```

## Contributing

1. Pick a ready issue: `gh issue list --state open --search "-is:blocked"`. GitHub issues are the only progress tracker.
2. Branch `<type>/<issue>-<slug>` and commit one-line [Conventional Commits](https://www.conventionalcommits.org/), e.g. `fix(ai): … (#27)`.
3. Run `make check` and `make test`, then open a PR to `main` with `Closes #n`.

**Working with an AI agent?** Start from [`AGENTS.md`](AGENTS.md). In Claude Code, `/implement-issue <n>` takes an issue to a PR, and `/review-pr <n>` reviews, fixes small gaps, waits for CI and merges.

## Security

- Secrets live only in `.env`, which is gitignored; `.env.example` is the template. Never commit a key.
- Every query is scoped to the caller's organization, and roles are enforced on the server.
- Report vulnerabilities privately to the maintainers, not in a public issue.
