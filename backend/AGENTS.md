# backend/AGENTS.md — FastAPI service + worker

This adds to the root [`AGENTS.md`](../AGENTS.md). Product rules live in [`docs/PRD.md`](../docs/PRD.md).

## Layout & flow
- `app/main.py`: the app, lifespan (Mongo/Beanie, MinIO, Qdrant, JetStream) and router mounting. **Register every new Beanie model in `init_beanie` here, AND in `app/worker.py` if the worker touches it.**
- Request path: `app/api/<domain>.py` (router, auth and role deps) → `app/services/<domain>.py` (logic) → `app/repositories/*` or the Beanie model directly.
- Background work: create a `ProcessingJob`, publish it with `services/jetstream.py`, and handle it in `services/jobs.py` (`JOB_HANDLERS` in `worker.py`). Report progress via `_mark(job, progress=…, stage_message=…)`. Blocking LLM calls go through `asyncio.to_thread`.
- The worker is a **separate process**. Anything initialized in `main.py`'s lifespan (e.g. `TextDocumentProcessor.init` for Qdrant) does NOT exist in the worker unless `worker.py` initializes it too (this was a real bug: policy-scoped compliance ran with no policies).
- Same gotcha, different shape: `docker-compose.prod.yml` runs the backend itself with `--workers 2` (and any real deployment may run more replicas than that). `services/collab.py`'s live collaborative-editing room state (the in-memory `Y.Doc` and connected WebSocket clients per contract) looks local but isn't safe to assume is — two collaborators can land on different processes. `services/collab_broadcast.py` (#86) relays every room's updates and awareness over NATS core pub/sub so replicas converge; if you touch room creation or the update/awareness path, keep it wired through there rather than assuming one process sees everyone. Manual check for the actual multi-worker case (not just the automated two-replica test in `tests/integration/test_collab_broadcast.py`): `make prod`, open the same contract's Edit tab in two browsers, confirm each sees the other's cursor and edits. Uvicorn round-robins `--workers 2` per-connection, so a couple of reconnects (or two browsers hitting it close together) is enough to land the two WebSocket connections on different worker processes without needing to prove which PID served which.

## Patterns to follow
- **Auth:** routers are mounted with `Depends(get_current_user)`. For contract access use `require_contract_role(Role.EDITOR)` from `app/deps/roles.py`. Never trust `created_by` or `org_id` from the client.
- **MCP bridge tools** (`app/services/mcp_bridge.py`, `/mcp-bridge`, called only by Hermes — never gated by `Depends(get_current_user)`, which is cookie auth): every tool re-verifies its own identity token (`services/mcp_identity.verify_identity_token`) and re-derives access the same way the REST API does (`check_contract_access` for a contract, `created_by=` for a policy). Keep the actual authorization + lookup logic in `app/services/mcp_tools.py` (plain, directly testable functions) — `mcp_bridge.py` itself should stay thin protocol glue.
- **Errors:** raise `HTTPBaseException` subclasses from `app/exceptions.py`. They serialize as `{"error": {"message", "code", "extra_details"}}`, and the frontend parses that shape. Concurrency conflicts return 409 with `extra_details.current_version`.
- **Activity:** call `services.activity.log_activity(...)` for user-visible actions. It maintains the hash chain, so don't write `ActivityLog` directly.
- **Notifications:** use `services.notifications.create_notification(...)`, which checks preferences itself.
- **AI agents:** build every agent with `**services.llm.agent_model_kwargs(role, reasoning)` (never `model=get_model(...)` directly) so automatic Ollama fallback applies uniformly; use `think: False`/`enable_thinking: False` unless the call site's `LLM_REASONING_*` setting says otherwise, time-bound every call, and validate structured output. On failure, raise; never return a "compliant" or empty default (PRD NFR-01).
- **Config:** add settings to `Settings` in `app/config.py` **and** to the root `.env.example`, with a comment.

## Commands
- `make check-backend`: `uv sync --locked --extra dev`, ruff critical rules (E9, F63, F7, F82), and an import smoke test of `app.main` and `app.worker`.
- `uv add <pkg>` (commit `uv.lock`) · `uvx ruff check app` (full lint, informational) · `make shell` (shell in the container).
- **Tests are required for every backend change**, wherever the code is deterministic. `make test` runs them (CI job `backend-tests` runs the same thing).
  - `tests/unit/`: pure logic, no I/O.
  - `tests/integration/`: real MongoDB via the `db` fixture (fresh database per test); HTTP via `api` / `make_client` (the ASGI app without its lifespan, so no Qdrant, MinIO or NATS); `register(client)` gives you a logged-in user.
  - Never test LLM-dependent behavior (agents, prompts, generated text, embeddings). Stub the agent at its boundary and test the deterministic handling around it.
- Python 3.11. The container venv is at `/opt/venv` (`UV_PROJECT_ENVIRONMENT`), so the host's `backend/.venv` is untouched.
