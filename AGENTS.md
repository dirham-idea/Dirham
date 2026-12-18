# AGENTS.md — Derham (Contract Lifecycle Management)

Instructions for AI coding agents. This file is read by Codex, Cursor and Copilot directly, and by Claude Code through the `CLAUDE.md` pointer file. The nearest nested file adds to it: [`backend/AGENTS.md`](backend/AGENTS.md) and [`frontend/AGENTS.md`](frontend/AGENTS.md).

## Where we are headed (read first)

1. **[`docs/PRD.md`](docs/PRD.md) is the source of truth for *what* to build.** It holds every requirement with a stable ID (`FR-AI-04`, `NFR-01` …), acceptance criteria, non-goals (§4), constraints (§10) and the milestone order (§13). It has **no statuses and no issue links**.
2. **GitHub issues are the only progress tracker** (open = to do, closed = done). They elaborate PRD requirements and cite their IDs: `gh issue view <n> --comments`. If an issue conflicts with the PRD, follow the PRD, and say so in your PR.
3. **Priority** follows the PRD milestone order (§13, M1 → M7). Issues carry native GitHub **"blocked by"** links:
   - Pick from the ready ones: `gh issue list --state open --search "-is:blocked"`.
   - See what's waiting: `--search "is:blocked"`.
   - Anything ready at the same time can be built in parallel. Each issue's dependency comment says what to coordinate.
4. **Don't touch the PRD when you finish an issue.** Edit it only when a requirement itself changes (new, reworded or dropped), and add a changelog line when you do.

**Two shared commands** live in `.agents/commands/` (Claude Code reads them through the `.claude/commands` symlink; agents without slash commands can open the file and follow it):
- `/implement-issue <n>`: issue → branch → implementation → PR.
- `/review-pr <n>`: review a PR against its issue and the PRD, then fix small gaps on its branch (one-line commits, pushed). It waits for CI, and once CI is green it merges, closes the issue and deletes the branches.

## Project map

```
backend/            FastAPI + Beanie (MongoDB) + agno agents — see backend/AGENTS.md
  app/api/          routers (one per domain), mounted in app/main.py
  app/services/     business logic + AI agents (segmenter, compliance_check, suggestions, embedding, extractor)
  app/models/       Beanie documents   app/dto/  request/response schemas
  app/worker.py     NATS JetStream consumer: runs extraction/compliance jobs, 1 at a time
frontend/           React 19 + Vite 7 + TanStack Router/Query + Tailwind v4 + shadcn/ui — see frontend/AGENTS.md
  DESIGN.md         the design system (tokens, components, states, motion, a11y, voice): read before any UI work
lawyer/             Dirham Avocat: the lawyer's phone app (PWA), its own product, talks only to the backend — see lawyer/AGENTS.md
docs/PRD.md         product requirements (source of truth)
scripts/            check.sh (CI), doctor.sh, llm.sh — called by the Makefile
docker-compose.yml  dev stack · docker-compose.prod.yml = prod overrides
.agents/skills/     shared agent skills (installed via `npx skills`, pinned in skills-lock.json)
.agents/commands/   shared slash commands (implement-issue, review-pr); .claude/{skills,commands} are symlinks here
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
| NVIDIA Brev (primary LLM): fill `.env` · switch provider · provision · tunnel · status · smoke · logs · delete | `make brev-env` · `make brev-use p=brev\|ollama` · `make brev-up [BREV_PROFILE=a6000\|a100\|h100]` · `make brev-tunnel` · `make brev-status` · `make brev-smoke` · `make brev-logs` · `make brev-down` |
| AI Chat (Hermes Agent): fill `.env` · render config + start · status · logs · stop | `make hermes-env` · `make hermes-up` · `make hermes-status` · `make hermes-logs` · `make hermes-down` |
| Seed starter policies | `make seed` |
| Everything | `make help` |

URLs: web http://localhost:3001 · lawyer app http://localhost:3012 · API docs http://localhost:8000/docs · MinIO http://localhost:9003 · Qdrant http://localhost:6333/dashboard · Neo4j Browser http://localhost:7474 (user `neo4j`, `NEO4J_PASSWORD`).

## Model layer (how the AI is wired today)

**NVIDIA Brev is the team's primary LLM provider.** Build and verify every AI change against it (`LLM_PROVIDER=brev`, see README "NVIDIA Brev"); local Ollama and the hosted APIs are fallbacks. Rules for any new or changed AI code:
- Build agents with `**agent_model_kwargs(role, reasoning)`, pick the call site's `LLM_REASONING_*` (add a new setting for a new call site), and read structured output through `structured_content(response, Schema, "AgentName")` — never trust `response.content` to be parsed.
- Never call `asyncio.run(...)` from a thread to reach Mongo/Qdrant: resolve DB/vector data on the caller's event loop first, then hand plain values to the `asyncio.to_thread` LLM call (the shared async clients are bound to one loop).
- A new Beanie model touched by a job must be added to `WORKER_DOCUMENT_MODELS` in `app/worker.py` (the test fixture initializes every model, so a gap only shows in the real worker).
- Time-bound work with `llm_call_timeout()` (Brev gets `BREV_LLM_TIMEOUT`), not hard-coded seconds.
- For a live check before a PR, `make brev-smoke` (or just the affected endpoint) against a running instance; delete it after (`make brev-down`).

- Every agent is built via `services/llm.py`'s `get_model(role, reasoning)` factory (PRD FR-AI-02, #27) — never construct `Ollama(...)`/`OpenAIChat(...)`/etc. directly in an agent file. `role="primary"` (extraction, compliance) vs `role="fast"` (suggestions, classifier) only changes which Ollama/Brev model id is picked; hosted providers use one configured model for both. Embeddings are `bge-m3` through `services/embedding_client.py` (FR-LAW-01): on Brev, dense (`/v1/embeddings`), sparse (`/pooling` token_classify + `/tokenize`) and the `bge-reranker-v2-m3` reranker are three vLLM pooling servers (tunnel ports 8002/8003/8004); locally, Ollama's `bge-m3` serves dense only (same vector space, so it is also Brev's dense fallback). `EMBED_PROVIDER` (unset follows `LLM_PROVIDER`) picks the side. Policies live in Qdrant `template_clauses_bge_m3` (named `dense` 1024 + `sparse` vectors, point ids `uuid5(template_id:clause_id)`); `make policies-reindex [DROP=1]` re-embeds them and retires the old `template_clauses_1`. The Journal Officiel corpus (#41) lives in `jo_corpus_bge_m3` (`services/jo_corpus.py`; dense on disk + int8 in RAM, sized for the 8 GB VPS): drop the export's JSONL into `backend/data/jo/` (gitignored), then `make jo-ingest` (resumable) and `make jo-check`. Arabic records get `text_type`/relations from the French index by `text_id`, and reversed PDF lines are repaired for embedding (`services/arabic_text.py`) with the original kept for quoting. Search policies and law only through `services/retrieval.py`'s `retrieve()` (FR-LAW-02, #22): dense + sparse prefetches fused with RRF (`RETRIEVAL_CANDIDATES` deep), reranked, kept at or above `RETRIEVAL_MIN_SCORE`, at most `RETRIEVAL_TOP_K`. On Ollama (no sparse head, no reranker) it runs dense-only and returns `hybrid`/`reranked` False with no threshold, so check those flags rather than assuming a reranked result. An unreachable embedder raises a typed LLM error, never an empty retrieval.
- `LLM_PROVIDER ∈ {ollama, brev, openai-compatible, openai, anthropic, google}`. `openai-compatible` covers Groq/vLLM/LM Studio/OpenRouter via `GROQ_API_KEY`/`GROQ_MODEL`/`GROQ_BASE_URL` (both it and `brev` build `agno.models.openai.like.OpenAILike`, not `OpenAIChat` — `OpenAIChat` maps `system` to `developer`, which non-OpenAI chat templates don't expect).
- **NVIDIA Brev (recommended primary backend, FR-AI-11/12):** one GPU instance we control, serving Qwen3.8-27B-FP8 through vLLM behind an OpenAI-compatible API, reached via `brev port-forward` (`BREV_LLM_BASE_URL`, default the tunnel at `host.docker.internal:8001/v1`). Every `Agent(...)` call site spreads `services.llm.agent_model_kwargs(role, reasoning)` instead of passing `model=` directly — this wires agno's native `FallbackConfig` so a Brev failure automatically retries on local Ollama (`LLM_FALLBACK_PROVIDER`, default `ollama`; `none` disables it) and logs the switch. A cached, TTL'd `GET /v1/models` probe skips straight to Ollama when Brev is already known down, instead of paying a connect timeout per call.
  - **Per-call reasoning:** each call site passes its own `LLM_REASONING_{EXTRACTION,CLASSIFIER,SUGGESTIONS,COMPLIANCE,REGENERATION}` (`off|low|medium|xhigh`) — sent as `chat_template_kwargs` to Qwen3.8. Ignored by Ollama (always `think: False`). Reasoning content (`reasoning_content`) is never stored or shown as a finding — only its presence is logged.
  - **Lifecycle:** `make brev-env/-up/-tunnel/-status/-smoke/-logs/-down` (`scripts/brev.sh`, `scripts/brev/startup.sh`) — GPU profiles `a6000`/`a100`/`h100` (`BREV_PROFILE`, never multi-GPU or >$3.30/hr, NFR-11), an idle/max-uptime watchdog on the instance (`BREV_IDLE_MINUTES`/`BREV_MAX_HOURS`), and a local spend ledger (`.brev-ledger.json`, gitignored) checked against `BREV_BUDGET_USD`.
- Env settings:
  - `OLLAMA_MODEL`: extraction and compliance (Ollama). Default `qwen3:14b`.
  - `SUGGESTIONS_OLLAMA_MODEL`: suggestions and the classifier (Ollama). Default `qwen2.5:7b`.
  - `OLLAMA_EMBED_MODEL`: default `bge-m3` (1024-dim, matches `EMBED_DIM`).
  - `EMBED_PROVIDER`/`EMBED_DENSE_URL`/`EMBED_SPARSE_URL`/`RERANK_URL`/`EMBED_MODEL`/`RERANK_MODEL`/`EMBED_DIM`/`POLICY_COLLECTION`: the embedder and reranker (see `.env.example`).
  - `OLLAMA_BASE_URL`: default is the host's Ollama at `host.docker.internal:11434`. Point it at a remote GPU box, or at `https://ollama.com` plus `OLLAMA_API_KEY` for Ollama Cloud.
  - `BREV_LLM_MODEL`/`BREV_LLM_BASE_URL`/`BREV_LLM_API_KEY`/`BREV_LLM_TIMEOUT`: the Brev vLLM endpoint. Never log or print `BREV_LLM_API_KEY`.
- A raw/failed/timed-out agent call raises `LLMUnavailable`/`LLMTimeout`/`LLMInvalidOutput` (`app/exceptions.py`, FR-AI-04) — use `services.llm.classify_llm_error(e)` to map a caught exception to one of these rather than swallowing it.
- `GET /health/llm` (`api/health.py`) reports `provider`, `primary`/`fallback`/`active` reachability (never a key), `embeddings` (dense/sparse/reranker reachability), `graph` (Neo4j reachability), plus the legacy `model`/`embed_model`/`llm`/`qdrant` fields (FR-AI-05). `GET /health/graph` returns the graph block alone.
- **Law library (FR-LAW-04, #24):** one YAML per law in `backend/app/law_corpus/dz/` (schema: `services/law_library.py` `LawSource`; workflow: that folder's README). Article text is copied from the JO only, never generated; `review.status` (`draft` → `machine_verified` → `reviewed` + `reviewed_by`) travels onto every article. `scripts/law_build.py` drafts a file from the JORADP corpus (`services/law_splitter.py` + `law_source_builder.py`); `make law-check` validates; `make law-import [f=…]` writes Neo4j (`Law`/`Article`/`REFERS_TO`/`COVERS`/`AMENDED_BY`… with ids `DZ-LOI-18-07`, `DZ-LOI-18-07-art-7`) and Qdrant `law_articles_bge_m3` (one point per article version × language), idempotently, embedding first so a dead embedder writes nothing.
- **Law in compliance (FR-LAW-05, #25):** the compliance job resolves law on its own loop (`services/law_retrieval.py` `resolve_law_context`): per clause, `retrieve()` on `law_articles_bge_m3` filtered to `LAW_JURISDICTION` (contracts have no jurisdiction yet, #18) and `in_force`; then one Neo4j query swaps each hit for its current `AMENDED_BY` version, drops anything `REPEALED_BY` (article or law), adds `REFERS_TO` depth 1, capped at `LAW_CONTEXT_MAX_ARTICLES`. The prompt gets a separate "Applicable law" block (`[Law article_id=…]`), and agents cite it in a finding's `law_references`. No law imported or `LAW_RETRIEVAL_ENABLED=false` → `law_skipped` (said in the summary); graph down → a failed check (`law_failed`, blocks APPROVE), never ungraphed articles; Qdrant down → the job fails. After the job, `record_findings` replaces the contract's `Finding` nodes (scoped by `org_id`) with `CITES` only to articles that were in the prompt; best effort, Mongo holds the findings of record.
- **Law citations and numeric rules (FR-LAW-06/07, #26):** after the agents, `services/law_citations.py` keeps a finding's `law_references` only when the article was in the prompt for one of its affected clauses (or cited by such an article) and the quote is in its stored FR/AR text after `rule_engine.normalize` (case, accents, Arabic diacritics, ة/ه, apostrophes; `…` elisions match in order). Dropped citations are counted in `law_check.citations`, and a finding that loses all of them is kept with `uncited: true`. Numeric limits live on articles in the source files (`numeric_limits`: topic, max/min, unit, verbatim `quote`, checked by the schema) and on the graph as `numeric_limits_json`; `rule_engine.evaluate_law_limits` compares the clause durations of each `LAW_TOPICS` topic with them, deterministically, before the agents. Each breach is a high `rule_engine` finding citing the limit's quote, and blocks APPROVE. A new topic needs its terms in `LAW_TOPICS`.
- **Clause extraction (FR-EXT-03, #45):** a clause's `text` is always a slice of the contract, never re-typed by a model. `services/clause_segmenter.py` splits on the contract's own numbering (Article N / premier, المادة + ordinals, 1. / 1.1, Arabic-Indic digits, Roman numerals; a number must continue the sequence, and the style of clause 1 owns the top level, so lists, contents tables, page footers and amounts stay body text). Then only the fast classifier runs, and if it is down the category is left for the user. Unnumbered documents go to `ClauseAnchors` in `EXTRACTION_WINDOW_CHARS` windows: the model returns ids, headings and each clause's first words, code finds them (spacing, case, quote styles and Arabic marks tolerated), and an anchor not found raises `LLMInvalidOutput`. Text before clause 1 becomes clause `0` "Preamble". `extraction_method`/`extraction_coverage` are stored; coverage under `EXTRACTION_MIN_COVERAGE` fails the stage. Ollama always gets `num_ctx` (`OLLAMA_NUM_CTX`), as its default silently cuts long prompts.
- **Legal review (FR-LAW-14/15, #10):** inside `check_compliance`, after the agents, `services/legal_reasoning.py` runs two agents (`LLM_REASONING_LAW`). The reasoning agent gets each clause with only the articles retrieved for it, in `LEGAL_REASONING_BATCH_CHARS` batches (`LEGAL_REASONING_CONCURRENCY` at once), and answers `void | reducible_by_judge | missing_mandatory | deviation_allowed | ok`. The checklist agent answers present/absent/not_applicable for each `mandatory_elements` entry (declared on law articles, quote checked by `make law-check`) of the contract's domains (`domains_for_contract`) and category. Code keeps a verdict only for a clause it was asked about, citing an article given for that clause, with a quote in its text; a violation of a `nature: suppletive` article becomes `deviation_allowed`; "present" must name a real clause. A failed or skipped answer is a failed check, never `ok`. Kept verdicts become findings (`legal_verdict`, `proposed_text`, source `legal_reasoning_agent`/`law_checklist`) that block APPROVE; the fix is applied only through the clause rewrite (FR-AI-07). Every law finding also carries Arabic (`title_ar`, `description_ar`, `proposed_text_ar`, and `quote_ar` on its law reference, kept only if it is in the article's official Arabic text). Reports go in `law_check.reasoning`/`checklist`.
- **Law in the UI (FR-LAW-08, #27):** `law_check.used` on the contract records which articles the last check used and for which clauses. `GET /contract/{id}/law` (viewer, `require_contract_role`) joins it with the graph (article text, law, JO ref, dates, links, `REFERS_TO`/`AMENDED_BY` between them) and with the contract's findings; a down graph is a 502, never an empty slice. The frontend shows it in the finding cards' "Legal basis" (`components/contracts/law-citation.tsx`) and in the contract's Law tab (`contract-law.tsx`, `?tab=law&article=…`).
- **Law domains (FR-FIELD-01, #48):** `app/law_corpus/domains.yaml` registers `civil` (base, every clause), `labor`, `commercial`, `data`, each with keywords, law-reference patterns, default contract categories and a facts schema; `services/law_domains.py` validates it (one base, unique slugs, known categories, compilable patterns) and gives `domains_for_category()`. Every law file has a required `domain:` and articles may add `also_domains:`; the import writes `Law.domain`, `(:Law)-[:IN_DOMAIN]->(:Domain)`, `Article.domains` and the Qdrant payload `domains` (indexed), so retrieval can filter by domain. `GET /law/domains` and `GET /law/articles?domain=` (a down graph is a 502, never an empty list).
- **Law graph (FR-LAW-03, #23):** Neo4j 5.26 (`neo4j` compose service, 512 MB heap + 256 MB page cache in a 1 GB limit, unpublished on the VPS). `services/law_graph.py`'s `LawGraph` is initialized in both `main.py` and `worker.py`; startup never fails on it (an unset `NEO4J_PASSWORD` or a down Neo4j only disables the graph and shows in health). Code that needs it calls `await LawGraph.driver()`, which retries once and raises `LLMUnavailable` rather than returning nothing. Constraints: unique `Jurisdiction.code`, `Law.law_id`, `Article.article_id`, `Topic.key`. On the VPS, `scripts/deploy.sh` writes a random `NEO4J_PASSWORD` into `.env` on the first deploy; Neo4j applies it only when its volume is first created, so never rotate it by editing `.env` alone.
- Streaming suggestions (`/suggestions/generate/stream`) works with `LLM_PROVIDER ∈ {ollama, brev, openai-compatible}` — Ollama via the raw `ollama` client, the other two via `openai.AsyncOpenAI(stream=True)`, both feeding the same NDJSON line parser. A connection failure before the first token falls back to Ollama; a failure after tokens were already sent yields a `StreamedError` instead.
- OCR for scans is hosted NVIDIA NIM (`NVIDIA_NIM_API_KEY`).
- **AI Chat (FR-AI-10):** `POST /chat/stream` (`app/api/chat.py`) runs a tool-calling loop inside the backend (`services/chat_agent.py`), streaming from the active provider's OpenAI-compatible endpoint (`brev`, `openai-compatible` or Ollama's `/v1`; reasoning `LLM_REASONING_CHAT`). Tools are the plain functions in `app/services/mcp_tools.py`, run as the logged-in caller with the same access checks as the REST API; refusals go back to the model as `{"error": …}`. It replaced the Hermes Agent bridge: Hermes's `identity_header` is fixed at connect time (not per request), so it could not scope tools per user. `services/mcp_bridge.py` and the `hermes` compose profile are no longer used by the chat.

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
- Deleting the dead-code modules listed in PRD open question Q-4.

**Never**
- Commit `.env` or any secret. Only `.env.example` is tracked. Never print resolved env or config values.
- Make an AI or infrastructure failure look like success: no `score=1.0`, empty findings or suggestions, or `rejected` on error (PRD NFR-01).
- Show fake data as real (the fake blockchain history was removed in #46; keep it removed). **Demo data exception:** `backend/scripts/seed_demo.py` (`make seed-demo email=…`) writes the scripted Batimed chantier for the competition demo. Every document it writes carries `demo_seed: True` and `make unseed-demo` deletes exactly those. Product code never branches on `demo_seed`; it renders whatever is stored.
- Build anything listed in PRD §4 Non-goals.
- Add frontend tests (no vitest/Playwright files under `frontend/`).
- Push directly to `main` from `implement-issue`, force-push shared branches, or hand-edit `frontend/src/routeTree.gen.ts`.

## Skills available (`.agents/skills/`)

Load the ones that match the task:

- **Backend:** `fastapi`, `uv-package-manager`, `python-testing-patterns`, `mongodb-schema-design`, `mongodb-query-optimizer`, `qdrant-clients-sdk`
- **Frontend:** `vercel-react-best-practices`, `vercel-composition-patterns`, `tanstack-query-best-practices`, `tanstack-router-best-practices`, `shadcn`, `tailwind-design-system`, `frontend-design`, `web-design-guidelines`
- **Process:** `writing-plans`, `test-driven-development`, `systematic-debugging`, `verification-before-completion`, `conventional-commit`, `pr-writer`, `security-review`
- **Infra:** `multi-stage-dockerfile`, `github-actions-templates`, `brev-cli` (NVIDIA Brev GPU instances: search, create, ports, stop)
- **Meta:** `find-skills`, `skill-creator`

Restore or refresh the skills with `npx skills experimental_install`, or `npx skills update -p`. `brev-cli` isn't in the registry: it's vendored from `brev agent-skill install`, so refresh it by re-running that and copying `~/.claude/skills/brev-cli` into `.agents/skills/`.
