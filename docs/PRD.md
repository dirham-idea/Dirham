# Derham — Product Requirements Document

| | |
|---|---|
| **Product** | Derham: AI-assisted contract lifecycle management (CLM) |
| **Version** | 2.3 |
| **Status** | Core pipeline and collaboration suite are live. M1 "Truthful AI" shipped for the AI agents (#27); its OCR remainder is #53. Next: M2 tenancy and treatment status (#50 → #51). |
| **Last updated** | 2026-09-27 |
| **Source of truth** | This file comes first. GitHub issues come second: they elaborate a requirement here. If an issue and this PRD disagree, this PRD wins until someone updates it in the same PR. |
| **Repo** | `wailbentafat/Contract-Lifecycle-Management` |

> **How to use this document (humans and agents).** Every requirement has a stable ID (`FR-<AREA>-NN`, `NFR-NN`) that is never renumbered. Code, commits, PRs and tests cite these IDs.
>
> - **Status values:** ✅ Shipped · 🟡 Partial or defective · 🔲 Planned · ⛔ Out of scope.
> - **Acceptance criteria** use the EARS pattern: `WHEN <trigger> THE SYSTEM SHALL <behavior>`.
> - **When you change behavior, update the matching row in the same PR.** That means its status, its issue/PR link, and the [Changelog](#18-changelog).

## Contents
1. [Summary](#1-summary)
2. [Problem & context](#2-problem--context)
3. [Goals](#3-goals)
4. [Non-goals](#4-non-goals)
5. [Users & personas](#5-users--personas)
6. [Glossary](#6-glossary)
7. [Core user journeys](#7-core-user-journeys)
8. [Functional requirements](#8-functional-requirements)
9. [Non-functional requirements](#9-non-functional-requirements)
10. [Architecture, stack & constraints](#10-architecture-stack--constraints)
11. [Key entities](#11-key-entities)
12. [Failure states](#12-failure-states)
13. [Known defects (verified in code)](#13-known-defects-verified-in-code)
14. [Roadmap & milestones](#14-roadmap--milestones)
15. [Success metrics](#15-success-metrics)
16. [Open questions](#16-open-questions)
17. [Traceability: issues ↔ requirements](#17-traceability-issues--requirements)
18. [Changelog](#18-changelog)

---

## 1. Summary

Derham takes a contract from upload to a signed decision:

1. It reads the document (DOCX, PDF, scan or pasted text).
2. It breaks the text into numbered clauses and classifies the contract type.
3. It checks those clauses against the organization's own policy library and produces scored, cited findings.
4. It gives a team a real review workflow: comments, @mentions, a reviewer's sign-off, a tamper-evident activity log, and conflict-safe editing.

Derham is local-first. The AI runs on a self-hosted model (Ollama) rather than a metered API.

## 2. Problem & context

Legal, procurement and finance reviewers negotiate contracts under time pressure. Today that means reading every clause by hand, checking it against policy documents kept somewhere else, and running the review over email with PDF attachments. Three things go wrong:

- **Missed risk.** Unlimited liability, one-sided termination or a missing indemnity gets through because nobody compared the clause with the policy.
- **No shared state.** Nobody knows who reviewed what, which version is current, or whether the latest edit overwrote a colleague's.
- **Untrustworthy tooling.** A generic AI tool gives a vague "looks fine". Nothing traces it back to your own policies, and it fails silently.

Derham exists to make each review **fast** (automatic extraction and checking), **grounded** (findings cite *your* policies), and **accountable** (every action is attributable and tamper-evident).

## 3. Goals

| ID | Goal |
|---|---|
| G-1 | A reviewer knows what a contract says and whether it is safe to sign within minutes of uploading it. |
| G-2 | Every AI finding cites the clause it applies to and the organization policy it relies on. |
| G-3 | The AI is truthful about itself. A failed, slow or unavailable model is shown as a failure. It never becomes an empty result or a "compliant" score. |
| G-4 | A team can run a review together with a complete, verifiable record of who did what. |
| G-5 | Edits are never lost. Concurrent saves are detected, not silently overwritten. |
| G-6 | The model can be swapped by configuration: local Ollama by default, hosted providers optional. |

## 4. Non-goals

Agents must **not** build these unless this section is changed first:

- **N-1 Real-time co-editing** (character-level merge, CRDT or OT). FR-COL-07 covers conflict detection and presence only.
- **N-2 E-signature capture.** `signed` is a status a human sets; Derham does not collect signatures.
- **N-3 Legal advice.** Findings are decision support, and the UI must not present them as legal opinion.
- **N-4 Blockchain anchoring as a shipped claim.** The fake "Blockchain Verified" UI was removed (#46). Anchoring is optional future work (FR-AUD-05) and must never be shown unless it has actually been verified.
- **N-5 Multi-currency, tax or usage-metered billing** (see #22 scope).
- **N-6 Mobile-native apps.** The web app must stay responsive; there are no native clients.

## 5. Users & personas

| Persona | Org role | Needs |
|---|---|---|
| **Reviewer / Legal counsel** | Editor | Upload, read the findings, comment, edit clauses, request changes. |
| **Approver** | Editor or Admin (assigned per contract) | A clear summary, then approve or request changes. Decides once. |
| **Workspace admin** | Admin | Invite the team, manage roles, curate the policy library, verify the audit log. |
| **Observer** (finance, management) | Viewer | Read contracts, findings and activity without changing anything. |
| **Operator / developer** | — | Run the stack locally or in prod, swap models, diagnose AI failures. |

## 6. Glossary

| Term | Definition |
|---|---|
| **Contract** | A `ContractDocument`: uploaded file or pasted text, plus extracted content, clauses, findings, status and version. |
| **Clause** | One segmented unit of a contract: `clause_id` (e.g. `2.1`), `heading`, `level`, `text`. |
| **Treatment** | The processing pipeline for a contract: extraction, then compliance. A contract is *treated* once both have completed. |
| **Policy (template)** | A reusable, versioned set of named clauses (optional numeric limit, mandatory flag), scoped to a country and policy type. Stored as `Template` and indexed in Qdrant. |
| **Finding / risk** | A structured compliance result: type, domain, severity, confidence, affected clauses, cited policy, remediation. |
| **Compliance score** | 0.0–1.0, averaged across the specialist agents that actually ran. |
| **Business status** | `draft · under_review · approved · rejected · signed`. Set by people or by a completed pipeline. |
| **Pipeline failure** | `processing_failed`. The pipeline stopped. This is *not* a business rejection. |
| **Job** | A `ProcessingJob` that runs on NATS JetStream, with its progress streamed over SSE. |
| **Organization (org)** | A workspace. Members have one of Admin > Editor > Viewer. |

## 7. Core user journeys

- **US-1 (P1) Upload & treat.** As a reviewer, I upload a contract and get back clauses, findings and a score without keeping the page open.
  *Acceptance:* Given a text-layer PDF, when I upload it and start treatment, then clauses appear, then findings and a score appear, with live progress shown throughout.
- **US-2 (P1) Check against my policies.** As a reviewer, I choose which saved policies to check against, and every finding names the policy it relies on.
- **US-3 (P1) Trust failures.** As a reviewer, when the AI is down or times out, I see an error and a Retry button. I never see an empty or "compliant" result instead.
- **US-4 (P1) Team review.** As an editor, I comment on a clause, @mention a colleague, and assign a reviewer, who then approves or requests changes.
- **US-5 (P2) Edit safely.** As an editor, if someone saved while I was editing, my save is rejected with a reload prompt, and I can see who else has the contract open.
- **US-6 (P2) Regenerate a clause.** As an editor, I ask the AI to rewrite a clause, review a diff, and confirm before anything is saved.
- **US-7 (P2) Prove the record.** As an admin, I can verify that the activity history has not been tampered with.

---

## 8. Functional requirements

### 8.1 Upload & processing pipeline — `FR-PIPE`

| ID | Requirement | Status | Issue/PR |
|---|---|---|---|
| FR-PIPE-01 | THE SYSTEM SHALL accept a contract as a file (PDF, DOCX, DOC, JPG, PNG, WEBP, HEIC, BMP, TIFF; ≤ 50 MB) or as pasted text, and store the original file in MinIO under a generated UUID key. | ✅ | #17 |
| FR-PIPE-02 | WHEN a contract is uploaded THE SYSTEM SHALL create it immediately in `draft` and defer extraction and compliance to background jobs. | ✅ | #17 |
| FR-PIPE-03 | THE SYSTEM SHALL run jobs through NATS JetStream in a separate worker process, one job at a time, with ack heartbeats, `max_deliver=3`, and a job counted as stale after 15 minutes without progress. | ✅ | — |
| FR-PIPE-04 | THE SYSTEM SHALL expose job progress by polling (`GET /jobs/{id}`) and by SSE (`GET /jobs/{id}/stream`). | ✅ | — |
| FR-PIPE-05 | WHEN a job crashes THE SYSTEM SHALL set `processing_failed` (never `rejected`) and offer `POST /contract/{id}/retry`. | ✅ | #25 (closed) |
| FR-PIPE-06 | THE SYSTEM SHALL expose one consolidated treatment state per contract (`GET /contract/{id}/treatment-status` → extraction and compliance each `pending/running/done/failed/stale`, `treated`, `next_action`). The UI SHALL NOT infer treatment from null fields. | 🔲 | #50 |
| FR-PIPE-07 | WHEN a user opens an untreated or failed contract THE SYSTEM SHALL show "Run treatment" or "Retry", which chains extract → compliance with live progress and updates the page without a reload. | 🔲 | #51 |
| FR-PIPE-08 | THE SYSTEM SHALL let the contracts list and dashboard filter and badge contracts as treated or untreated. | 🔲 | #51 |
| FR-PIPE-09 | WHEN compliance completes THE SYSTEM SHALL set the business status to `under_review` at most. `approved`, `rejected` and `signed` SHALL come only from a human, through the status endpoint or the approval workflow (FR-COL-06). | 🔲 | #50 (D-9) |
| FR-PIPE-10 | Every contract- and job-scoped endpoint (`GET /contract/`, `GET /contract/{id}`, `/file`, `/extract-clauses`, `/compliance-check`, `/retry`, `PUT /{id}/status`, `/jobs/{id}` and `/stream`, `/presence/*`, `PUT /comments/{id}/resolve`) SHALL check the caller's role in the contract's org: Viewer to read, Editor to run or edit, and a status change SHALL follow FR-PIPE-09. The list SHALL return only the caller's orgs. Contracts without `org_id` SHALL NOT bypass the check. | 🔲 | #50 (D-8) |

### 8.2 Extraction & segmentation — `FR-EXT`

| ID | Requirement | Status | Issue/PR |
|---|---|---|---|
| FR-EXT-01 | THE SYSTEM SHALL parse DOCX directly and try digital text extraction on PDFs first. | ✅ | — |
| FR-EXT-02 | WHEN a page has no usable text layer THE SYSTEM SHALL fall back to OCR via the NVIDIA NIM `nemoretriever-ocr` endpoint. | ✅ | — |
| FR-EXT-03 | THE SYSTEM SHALL segment text into hierarchical clauses (`clause_id`, `heading`, `level`, `text`) for LTR and Arabic/RTL numbering. | ✅ | — |
| FR-EXT-04 | THE SYSTEM SHALL classify each contract into exactly one of: Credit Facility, Security, Islamic Finance, Real Estate, Employment, Commercial, Procurement. A category the user set is never overwritten. | ✅ | — |
| FR-EXT-05 | WHEN OCR or parsing fails THE SYSTEM SHALL fail the upload or job with a typed error. It SHALL NOT store the error message as contract content. | 🟡 | #53 (D-3) |

### 8.3 Compliance & risk — `FR-COMP`

| ID | Requirement | Status | Issue/PR |
|---|---|---|---|
| FR-COMP-01 | THE SYSTEM SHALL run two specialist agents (general compliance, and tariff/financial risk) one after the other, with a 150 s cap each. | ✅ | — |
| FR-COMP-02 | WHEN the user selects policies THE SYSTEM SHALL retrieve those policies' clauses from Qdrant (filtered by `template_id`), inject them as the agents' source of truth, and cite the user-facing policy name in `policy_violations`. | ✅ | #18, #27 (D-1 fixed) |
| FR-COMP-03 | THE SYSTEM SHALL roll results up into an overall score, counts by severity, missing critical clauses, an executive summary, a recommendation (approve / review) and required actions, and SHALL persist all of them on the contract (not only on the job). | 🟡 | #50 (D-11) |
| FR-COMP-04 | WHEN every agent fails or times out THE SYSTEM SHALL fail the job. | ✅ | — |
| FR-COMP-05 | WHEN any single agent fails THE SYSTEM SHALL record that agent as failed and exclude it from the score. It SHALL NOT contribute `score=1.0` or empty findings. | ✅ | #27 (D-2 fixed) |
| FR-COMP-06 | WHEN a clause or the contract content changes after extraction or compliance ran (clause regeneration, or `PUT /contract/{id}` with `content`) THE SYSTEM SHALL mark the results `stale` and never keep showing the old clauses or passing score as current. | 🔲 | #26 (D-10) |
| FR-COMP-07 | THE SYSTEM SHALL decide whether to wire the deterministic rule engine (`services/rule_engine.py`: unlimited liability, one-sided termination, missing indemnity) into compliance, or delete it. | 🔲 | Q-3 |

### 8.4 Policy library — `FR-POL`

| ID | Requirement | Status | Issue/PR |
|---|---|---|---|
| FR-POL-01 | THE SYSTEM SHALL let users create, edit and delete policies: named clauses with optional numeric limit and mandatory flag, a country, a policy type, and a `draft → active → archived` lifecycle. | ✅ | #18 |
| FR-POL-02 | WHEN a policy is saved THE SYSTEM SHALL re-embed its clauses (`nomic-embed-text`, 768-dim) into Qdrant. | ✅ | — |
| FR-POL-03 | THE SYSTEM SHALL support search and facets by field and country, plus a discovery tab to import policies into "my library" under a custom name. | ✅ | #18, #42 |
| FR-POL-04 | THE SYSTEM SHALL enforce ownership on the server. Client-sent `created_by` is ignored. | ✅ | #42 |

### 8.5 AI assistance & model layer — `FR-AI`

| ID | Requirement | Status | Issue/PR |
|---|---|---|---|
| FR-AI-01 | WHILE a user edits contract text THE SYSTEM SHALL stream 3–5 typed, scored clause suggestions (`add / modify / improve …`). | ✅ | #6 |
| FR-AI-02 | THE SYSTEM SHALL build every model through one factory (`get_model(role)`) that honors `LLM_PROVIDER ∈ {ollama, openai-compatible (groq, vllm, lmstudio, openrouter), openai, anthropic, google}`. No agent constructs `Ollama(...)` directly. | ✅ | #27 |
| FR-AI-03 | THE SYSTEM SHALL remove the stub `gemini_pro_connector` and the unauthenticated `/agno` AgentOS mount from the production path. | ✅ | #27 (D-4) |
| FR-AI-04 | WHEN the model is unreachable, times out, or returns invalid output THE SYSTEM SHALL raise a typed error (`LLMUnavailable`, `LLMTimeout`, `LLMInvalidOutput`) that maps to 502/504 with a machine-readable code. Suggestions SHALL NOT silently return `[]`. | ✅ | #27 |
| FR-AI-05 | THE SYSTEM SHALL expose `GET /health/llm` (provider, model, embed model, reachability, Qdrant). The UI SHALL disable AI actions, with an explanation, while it is unhealthy. | ✅ | #27 |
| FR-AI-06 | THE SYSTEM SHALL apply the same timeout and `think: False` hardening to the segmenter as to the other agents. | ✅ | #27 |
| FR-AI-07 | WHEN a user regenerates a clause THE SYSTEM SHALL show an old-vs-new diff with **Confirm & Save / Discard**, persist it only on confirm via `PATCH /contract/{id}/clauses/{clause_id}`, bump the version, log activity, and mark compliance stale. Discard SHALL NOT write anything. | 🔲 | #26 |
| FR-AI-08 | The Copilot panel SHALL show only backend data: the clause's real findings (from `risks[].affected_clauses`) and backend-generated rewrites. No local heuristics, invented risk levels or fake progress delays (`lib/ai-copilot-engine.ts` removed). | 🔲 | #26 (D-12) |
| FR-AI-09 | THE SYSTEM SHALL log per-agent latency, model and errors with structured logging, not `print()`. | ✅ | #27 |
| FR-AI-10 | WHEN a user asks the AI Chat a question THE SYSTEM SHALL answer only from retrieved context (the selected contract's clauses, findings and selected policies, or else the caller's own policy library), stream the answer, and return server-built sources limited to clauses and policies that were actually retrieved and cited. WHEN the context doesn't cover the question THE SYSTEM SHALL say so. It SHALL NOT show invented sources or confidence scores, and SHALL enforce contract access (Viewer or higher). | 🔲 | #56 (D-12) |

### 8.6 Auth & onboarding — `FR-AUTH`

| ID | Requirement | Status | Issue/PR |
|---|---|---|---|
| FR-AUTH-01 | THE SYSTEM SHALL authenticate with email and password over httpOnly JWT cookies (30 min access, 7 day refresh). | ✅ | — |
| FR-AUTH-02 | WHEN a user without an org uploads for the first time THE SYSTEM SHALL create their org automatically. | ✅ | #30 |
| FR-AUTH-03 | WHEN an invited email registers THE SYSTEM SHALL attach it to the inviting org automatically. | ✅ | #31 |

### 8.7 Collaboration suite — `FR-COL` (epic #19, closed)

| ID | Requirement | Status | Issue/PR |
|---|---|---|---|
| FR-COL-01 | THE SYSTEM SHALL scope every contract to an org and rank roles Admin > Editor > Viewer, so that a "≥ Editor" check also admits Admins. | ✅ | #30 |
| FR-COL-02 | Admins SHALL bulk-invite by email (members are added now, or later as pending invites), change roles, and remove members. An org SHALL never be left with zero Admins. | ✅ | #31 |
| FR-COL-03 | Members SHALL comment on a contract or on a specific clause, and resolve threads. Only the author can delete a comment. | ✅ | #32 |
| FR-COL-04 | THE SYSTEM SHALL keep a per-contract activity feed in which every entry stores `SHA-256(prev_hash + fields)`. `GET /activity/verify` (Admin) SHALL report the first broken entry. | ✅ | #33 |
| FR-COL-05 | THE SYSTEM SHALL deliver in-app notifications for @mentions (only to users with access), status changes, role changes, reviewer assignment and decisions. It SHALL check stored preferences *before* creating a notification. | ✅ | #34 |
| FR-COL-06 | An Editor SHALL assign a reviewer. Only that reviewer SHALL decide (approve / request changes, with an optional note), and only once. This decision is separate from the AI status. | ✅ | #35 |
| FR-COL-07 | WHEN a save carries a stale `version` THE SYSTEM SHALL reject it with 409 (`current_version`). THE SYSTEM SHALL show live edit presence over SSE. | ✅ | #36 |

### 8.8 Contract detail page — `FR-UI` (#24; also covers closed #28)

| ID | Requirement | Status | Issue/PR |
|---|---|---|---|
| FR-UI-01 | THE SYSTEM SHALL show a sticky header with title, status badge, version, score ring and working actions (Submit, Approve, Reject, Mark signed, Run/Retry treatment). | 🔲 | #24 |
| FR-UI-02 | THE SYSTEM SHALL show a stable 4-card metric row with skeletons and guided empty states, with no layout shift between treated and untreated contracts. | 🔲 | #24 |
| FR-UI-03 | Clause preview counts SHALL be correct (preview N of total, plus a link). Risks SHALL be filterable by severity and deep-link to the clause. Clauses SHALL be searchable. | 🔲 | #24 |
| FR-UI-04 | THE SYSTEM SHALL use the same 8000-character suggestion cap in the edit tab as in the write flow (currently 1200). | 🔲 | #24 |
| FR-UI-05 | Loading and error states SHALL offer retry. There SHALL be no dead buttons: anything unavailable is disabled with a tooltip. | 🔲 | #24 |

### 8.9 Settings — `FR-SET`

| ID | Requirement | Status | Issue/PR |
|---|---|---|---|
| FR-SET-01 | Notification preferences SHALL persist and gate delivery. | ✅ | #34 |
| FR-SET-02 | The Team tab SHALL be data-driven (real members, invites, roles). | ✅ | #31 |
| FR-SET-03 | Preferences (language, timezone) and Contract Defaults (default policy from real active policies, approval workflow, retention > 0, Admin-only) SHALL persist via `GET/PATCH /settings` and be honored in the create flows. | 🔲 | #21 |
| FR-SET-04 | The "This is only a demo page." footer (now on `/profile`) SHALL be removed once the page is wired. | 🔲 | #21 |

### 8.10 Audit trail — `FR-AUD`

| ID | Requirement | Status | Issue/PR |
|---|---|---|---|
| FR-AUD-01 | THE SYSTEM SHALL record an attributable event for every meaningful action (contract/clause/policy/compliance/comment/approval/settings/billing changes, login). Writing the event SHALL NOT block the request, and a failure to write it SHALL raise an alert. | 🟡 | #49 (contract activity exists: FR-COL-04) |
| FR-AUD-02 | THE SYSTEM SHALL offer `GET /contracts/{id}/versions` with real versions (content hash, author, diff summary), shown in a Versions tab. | 🔲 | #47 |
| FR-AUD-03 | THE SYSTEM SHALL offer an org-level audit page with filters and CSV export, gated by role. | 🔲 | #49 |
| FR-AUD-04 | Audit writes SHALL add < 100 ms p95 to a contract update. Lists SHALL be paginated. | 🔲 | #49 |
| FR-AUD-05 | *(Optional)* THE SYSTEM SHALL batch-anchor hash roots (Hyperledger Fabric or a documented timestamping fallback) and SHALL display "anchored" only when verified. | 🔲 | #48, N-4 |

### 8.11 Integrations — `FR-INT` (#20)

| ID | Requirement | Status | Issue/PR |
|---|---|---|---|
| FR-INT-01 | THE SYSTEM SHALL send signed outbound webhooks (`contract.approved`, `compliance.completed`) with retries and a delivery log. | 🔲 | #20 |
| FR-INT-02 | THE SYSTEM SHALL provide a HubSpot connector first (OAuth, push approved contract plus compliance summary, manual and auto sync). | 🔲 | #20 |
| FR-INT-03 | THE SYSTEM SHALL provide a Salesforce connector, then inbound prefill and two-way sync. | 🔲 | #20 |
| FR-INT-04 | Credentials SHALL be encrypted per org and never sent to the frontend. | 🔲 | #20 |

### 8.12 Billing — `FR-BILL` (#22)

| ID | Requirement | Status | Issue/PR |
|---|---|---|---|
| FR-BILL-01 | THE SYSTEM SHALL support Stripe Checkout, the Customer Portal, and webhook-driven `Subscription` state with idempotent `PaymentEvent`s. | 🔲 | #22 |
| FR-BILL-02 | THE SYSTEM SHALL gate plans on the server. An over-limit action returns 402/403 `upgrade_required`, which the UI renders as a paywall. | 🔲 | #22 |
| FR-BILL-03 | Return pages SHALL reconcile via `GET /billing/subscription` and SHALL NOT trust query parameters. | 🔲 | #22 |

---

## 9. Non-functional requirements

| ID | Requirement | Status |
|---|---|---|
| NFR-01 **Truthfulness** | No code path SHALL turn an infrastructure or AI failure into a business outcome (`rejected`, `score=1.0`, empty findings or suggestions). | 🟡 (AI agents ✅ #27; OCR errors still saved as content: #53) |
| NFR-02 **Tenancy** | Every read and write SHALL be scoped by `org_id`, with roles enforced on the server and ownership never taken from the client. | 🟡 (D-8, #50) |
| NFR-03 **Secrets** | No secrets in git, the frontend bundle or logs. `.env` is untracked, and `.env.example` is the template. | ✅ (2026-09-27; history still contains old keys, see D-6) |
| NFR-04 **Local-first** | The full stack SHALL run on one machine with `make setup && make up`. Hosted AI providers are optional. | ✅ |
| NFR-05 **Throughput** | One LLM job at a time per worker, which keeps the host from overheating. Throughput scales by adding workers or a separate GPU host, not by running jobs concurrently on one Ollama. | ✅ |
| NFR-06 **Latency** | Suggestions: first streamed item < 10 s on the 7B model. Compliance: < 5 min for a 30-clause contract on the 14B model. | 🟡 (unmeasured) |
| NFR-07 **Accessibility & responsiveness** | Keyboard reachable. Metric cards collapse to 2 columns on tablet. | 🟡 |
| NFR-08 **CI safety** | Every PR SHALL pass `make check` (backend critical lint + import smoke test, frontend typecheck + build, compose config) and `make test`. | ✅ |
| NFR-10 **Tests** | Every backend change SHALL ship unit and/or integration tests (`backend/tests/`, real MongoDB, run in CI). LLM-dependent behavior is NOT tested; agents are stubbed at their boundary. The frontend has no tests by design. | ✅ (harness 2026-09-27) |
| NFR-09 **i18n** | Clause extraction handles Arabic/RTL. The UI is English only for now. | ✅ / 🔲 (#21) |

## 10. Architecture, stack & constraints

```
frontend (React 19 · Vite 7 · TanStack Router/Query · Tailwind v4 · shadcn/ui)  :3001
   │  httpOnly-cookie JWT, REST + SSE
backend  (FastAPI · Beanie/Mongo · agno agents)                                :8000
   ├── MongoDB 7        contracts, users, orgs, jobs, activity, comments …
   ├── MinIO            original uploaded files
   ├── Qdrant 1.15      policy clause vectors (collection template_clauses_1, 768-dim)
   ├── NATS JetStream   job queue ──► worker (python -m app.worker, 1 job at a time)
   ├── Ollama (host)    qwen3:14b · qwen2.5:7b · nomic-embed-text
   └── NVIDIA NIM       hosted OCR for scans
```

**Model layer:** every agent is built through `services/llm.py`'s `get_model(role)` factory (FR-AI-02, #27), which honors `LLM_PROVIDER`. `role="primary"` (extraction, compliance) vs `role="fast"` (suggestions, classifier) only changes which Ollama model id is picked today; hosted providers use one configured model for both.

| Role | Setting | Default | Where |
|---|---|---|---|
| Extraction and compliance agents | `OLLAMA_MODEL` | `qwen3:14b` | `services/segmenter.py`, `services/compliance_check.py` |
| Suggestions and classifier | `SUGGESTIONS_OLLAMA_MODEL` | `qwen2.5:7b` | `services/suggestions.py`, `segmenter.classify_category` |
| Embeddings (always Ollama, regardless of `LLM_PROVIDER`) | `OLLAMA_EMBED_MODEL` | `nomic-embed-text` (must be 768-dim) | `services/embedding.py` |
| Endpoint | `OLLAMA_BASE_URL` (+ optional `OLLAMA_API_KEY`) | `http://host.docker.internal:11434` | every Ollama agent |
| OCR | `NVIDIA_NIM_API_KEY` | — | `services/extractor.py` |

`LLM_PROVIDER ∈ {ollama, openai-compatible, openai, anthropic, google}`; `openai-compatible` covers Groq/vLLM/LM Studio/OpenRouter via `GROQ_API_KEY`/`GROQ_MODEL`/`GROQ_BASE_URL`. Streaming suggestions (`/suggestions/generate/stream`) still requires `LLM_PROVIDER=ollama` — it talks to the raw `ollama` client directly for NDJSON, not through the factory.

**Constraints**

- **Python and backend:** Python 3.11 (`>=3.11,<3.12`), managed with `uv` only. Keep using Beanie ODM and agno 3.x; don't add a second agent framework.
- **Frontend:** managed with `pnpm@9` only (no npm or yarn lockfiles). Routes are file-based TanStack routes under `src/routes`; `routeTree.gen.ts` is generated, never hand-edited.
- **Jobs:** long AI work runs as a JetStream job, never inline in a request.
- **Status handling:** business status and pipeline state are separate. Never write `rejected` on a pipeline error.
- **Embeddings:** changing the embedding model or dimension means recreating the Qdrant collection and re-indexing every policy.

## 11. Key entities

| Entity (Beanie model) | Key fields |
|---|---|
| `ContractDocument` | file_name, file_id, content, clauses[], risks/findings, compliance_score, category, status, version, org_id, created_by |
| `ProcessingJob` | job_type (`extract_clauses` / `compliance_check`), contract_id, status, progress, stage_message, result, error |
| `Template` (policy) | name, clauses[{clause_id, title, text, limit?, mandatory}], country, policy_type, status, version, created_by |
| `Organization` · `Membership` · `Invite` | role ∈ {admin, editor, viewer} |
| `ActivityLog` | org_id, contract_id, actor, action, fields, prev_hash, hash |
| `Comment` · `Approval` · `Notification` · `NotificationPreferences` · `ContractPresence` · `User` | — |

## 12. Failure states

| Trigger | Required behavior | Recovery |
|---|---|---|
| Ollama unreachable | Job → `failed` with `LLMUnavailable`. Contract → `processing_failed`. Health reports down. | Retry after `make llm-check` passes. |
| An agent times out (> 150 s) | That agent is marked failed and excluded from the score. If every agent fails, the job fails. | Retry. |
| OCR key missing or failing | The upload or job fails with a clear message. The error text is never stored as content. | Set `NVIDIA_NIM_API_KEY`, then retry. |
| Worker crash mid-job | The job is treated as stale after 15 min and JetStream redelivers it (max 3). | Automatic, or manual retry. |
| Stale save | 409 with `current_version`, plus a reload prompt. | Reload and re-apply. |
| Activity row tampered | `/activity/verify` returns the first broken entry. | Investigate. The record is evidence. |

## 13. Known defects (verified in code)

| ID | Defect | Violates | Fix in |
|---|---|---|---|
| **D-1** | The worker process (`app/worker.py`) never calls `TextDocumentProcessor.init`, so a policy-scoped compliance check (which runs in the worker) retrieves **no** policy clauses. `_resolve_policy_context` then returns `""`, and the agents run with no knowledge base and no policies. The fallback agno knowledge collection `company_policies` is never populated by anything. | FR-COMP-02, G-2 | ✅ Fixed in #27 |
| **D-2** | `_run_specialist_agent` returns `{"findings": [], "compliance_score": 1.0}` on any exception, or when the output contains "unable to check". One broken agent inflates the score. | FR-COMP-05, NFR-01 | ✅ Fixed in #27 |
| **D-3** | `DocumentExtractor` returns strings such as `"Error: NVIDIA_NIM_API_KEY is not configured."`, which are saved as contract `content` and then segmented as if they were a contract. The extraction also runs synchronously inside the async upload handler. | FR-EXT-05 | #53 |
| **D-4** | `services/agent.py` holds a stub "Groq" connector that returns canned text. `main.py` mounts agno `AgentOS` at `/agno` **without authentication**, which exposes an LLM agent to anyone who can reach the API. | FR-AI-03 | ✅ Fixed in #27 |
| **D-5** | Suggestions swallow every error (`[]` or a silent end of stream). `print()` is used instead of logging. | FR-AI-04, FR-AI-09 | ✅ Fixed in #27 |
| **D-6** | `.env` with real third-party keys was committed in git history until 2026-09-27. | NFR-03 | Rotate the keys (ops task) |
| **D-8** | Tenancy holes. `GET /contract/` returns **every org's** contracts. `GET /contract/{id}`, `/file`, `/extract-clauses`, `/compliance-check`, `/retry`, `PUT /{id}/status`, `/jobs/{id}` (which returns the findings), presence and comment-resolve check only that the caller is logged in, not their org. Any user can mark any contract `approved` or `signed`, bypassing the reviewer. `require_contract_role` also lets contracts without `org_id` through. | NFR-02, FR-PIPE-10, FR-COL-06 | #50 |
| **D-9** | `run_compliance_check_job` (`services/jobs.py`) sets the business status to `APPROVED` when `recommendation == "APPROVE"` and score ≥ 0.9, so the AI alone approves contracts with no human decision. Since #27 a partial result (any agent failed) is forced to `REVIEW_REQUIRED`, so failed agents can no longer trigger it. | FR-PIPE-09, FR-COL-06, NFR-01 | #50 |
| **D-10** | `PUT /contract/{id}` with new `content` keeps the old `clauses`, `risks` and `compliance_score`, so the UI shows analysis of text that no longer exists. | FR-COMP-06 | #26 |
| **D-11** | Metrics, executive summary, recommendation and required actions are stored only in `ProcessingJob.result`, so after a reload the contract has just a score and findings. | FR-COMP-03 | #50 |
| **D-12** | Fake AI surfaces. The AI Chat page (`routes/(app)/ai-chat.tsx`, `components/ai-chat/constants.ts`) returns canned keyword-matched answers after a fake 1.5 s delay, with **fabricated sources** ("AAOIFI Standard FAS 28", "Internal Shariah Policy") and **fabricated confidence** (95%, 98%). The Copilot panel's `analyzeClause()` (`lib/ai-copilot-engine.ts`) invents issues, risk levels and compliance gaps locally. | G-2, G-3, NFR-01, FR-AI-08, FR-AI-10 | #26 (Copilot), #56 (AI Chat) |
| **D-7** | Dead code: `services/{classifier,compliance_with_prompt,consistency_checker,fabric}.py`, `repositories/{risk_repo,templates_repo}.py`, `api/risk.py` (not mounted), an empty `api/analytics.py`, and ~1000 vendored `backend/blockchain/fabric-samples` files. | Maintainability | Cleanup issue (Q-4) |

## 14. Roadmap & milestones

Order matters. Derham's value is *trustworthy* review, so the AI has to stop lying before anything else is built on top of it.

| Milestone | Scope | Issues | Why now |
|---|---|---|---|
| **M1 Truthful AI** (P0) | FR-AI-02..06, FR-AI-09, FR-COMP-02 (D-1), FR-COMP-05, FR-EXT-05 | #27 ✅ · #53 | AI agents shipped in #27. Remaining: OCR failures must not become contract text (D-3, #53). |
| **M2 Treatment lifecycle & tenancy** (P0) | FR-PIPE-06..10, FR-COMP-03 (D-8, D-9, D-11) | #50 (backend) → #51 (UI) | Cross-org access and AI auto-approval are critical. The detail page and dashboard need one truthful state. |
| **M3 Real AI assistance** (P1) | FR-AI-07, FR-AI-08, FR-COMP-06 (D-10), FR-AI-10 (D-12) | #26 → #56 | Both assistant surfaces show fake AI today (D-12), and legal text is changed without confirmation. #26 first: its grounding (findings plus policy retrieval, citation checks) is reused by #56. |
| **M4 Detail page & settings** (P1) | FR-UI-*, FR-SET-03..04 | #24, #21 | Polish on top of truthful data. |
| **M5 Audit trail** (P2) | FR-AUD-* | #47, #49, #48 | Builds on the activity hash chain (FR-COL-04). |
| **M6 Integrations** (P3) | FR-INT-* | #20 | Webhooks first, since they unblock every CRM through Zapier or Make. |
| **M7 Billing** (P3) | FR-BILL-* | #22 | Only once there is something worth paying for. Needs M1–M4. |

## 15. Success metrics

These are measured after launch; they are not release gates.

| ID | Metric | Target |
|---|---|---|
| SC-01 | Median time from upload to treated contract (30 clauses, 14B model on the reference machine) | < 5 min |
| SC-02 | Share of findings citing a policy the user selected | ≥ 90 % |
| SC-03 | Silent AI failures (failures shown as success, empty or compliant) | 0 |
| SC-04 | Share of reviews finishing with a recorded reviewer decision | ≥ 70 % |
| SC-05 | Lost edits reported | 0 |

## 16. Open questions

| ID | Question | Owner | Status |
|---|---|---|---|
| Q-1 | Which hosted provider do we support first behind `LLM_PROVIDER`: Groq (already in config) or an OpenAI-compatible endpoint in general? | Team | Open |
| Q-2 | Copilot panel and AI Chat: wire them to the backend suggestions agent, or hide them until then? | Team | Resolved 2026-09-27: **option B**, make both real. The Copilot shows real findings and backend rewrites (#26); AI Chat becomes a contract- and policy-grounded assistant with verified citations (#56). |
| Q-3 | Rule engine: wire it in as a deterministic pre-check that complements the LLM, or delete it? | Team | Open |
| Q-4 | Delete the vendored `fabric-samples` and the dead services (D-7)? | Team | Open |
| Q-5 | #28 had no written spec. Resolved: it is the UI rework of the contract detail and treatment flow, run on top of #50/#51 and tracked against FR-UI-*. | Issue author | Resolved 2026-09-27 |
| Q-6 | Epic #19: all children are closed. Close it? | Team | Resolved: closed 2026-09-26 |

## 17. Traceability: issues ↔ requirements

| Issue | State | Requirements |
|---|---|---|
| #17, #18, #6, #3–#5, #40 | closed | FR-PIPE-01/02, FR-POL-01/03, FR-AI-01, editor fixes |
| #19 (#30–#36) | closed | FR-COL-01..07, FR-AUTH-02/03, FR-SET-01/02 |
| #20 | open | FR-INT-01..04 |
| #21 | open | FR-SET-03, FR-SET-04 |
| #22 | open | FR-BILL-01..03 |
| #23 | closed, split into #47–#49 | — |
| #47 | open | FR-AUD-02 |
| #48 | open | FR-AUD-05, D-7 (`fabric.py`) |
| #49 | open | FR-AUD-01, FR-AUD-03, FR-AUD-04 |
| #24 | open | FR-UI-01..05 |
| #25 | closed, split into #50/#51 | FR-PIPE-05 |
| #50 | open | FR-PIPE-06, FR-PIPE-09, FR-PIPE-10, FR-COMP-03, NFR-02, D-8, D-9, D-11 |
| #51 | open | FR-PIPE-07, FR-PIPE-08 |
| #26 | open | FR-AI-07, FR-AI-08, FR-COMP-06, D-10, D-12 (Copilot) |
| #56 | open | FR-AI-10, D-12 (AI Chat) |
| #27 | closed (PR #52, #54) | FR-AI-02..06, FR-AI-09, FR-COMP-02/05, D-1, D-2, D-4, D-5 |
| #53 | open | FR-EXT-05, NFR-01 (OCR path), D-3 |
| #28 | closed | FR-UI-* (covered by #24) |

## 18. Changelog

| Date | Version | Change |
|---|---|---|
| 2026-09-27 | 2.3 | Synced with shipped work: #27 closed. M1 shipped for the AI agents: `get_model(role)` factory (FR-AI-02), stub connector and `/agno` removed (FR-AI-03), typed LLM errors (FR-AI-04), `GET /health/llm` and UI gating (FR-AI-05), segmenter hardening (FR-AI-06), structured logging (FR-AI-09). FR-COMP-02 (D-1) and FR-COMP-05 (D-2) marked shipped. OCR remainder (FR-EXT-05, D-3) moved to new issue #53. NFR-01 stays partial until #53 lands. D-9 reworded: partial results can't auto-approve anymore, but the AI still approves on its own (#50). Q-2 resolved (option B: make both AI surfaces real): FR-AI-08 rewritten for the Copilot (#26), new FR-AI-10 for AI Chat (#56), new defect D-12 (fabricated sources and confidence), M3 renamed "Real AI assistance". |
| 2026-09-27 | 2.2 | Synced with the reorganized tracker: #25 → #50 (backend) and #51 (UI); #23 → #47/#48/#49; #19 and #28 closed. Critical issue bodies rewritten against this PRD. |
| 2026-09-27 | 2.1 | Added verified defects D-8 (tenancy holes), D-9 (AI auto-approval), D-10 (stale analysis after a content edit) and D-11 (compliance summary not persisted). Added FR-PIPE-09/10 and NFR-10 (backend tests required, no LLM tests, no frontend tests). Marked NFR-02 and FR-COMP-03 partial. Resolved Q-5. |
| 2026-09-27 | 2.0 | Restructured into an agent-ready PRD: stable requirement IDs, EARS acceptance criteria, status per requirement, traceability. Added verified defects D-1..D-7 and the roadmap M1–M7. Removed the claim that compliance currently uses the Qdrant policy library end to end (see D-1). |
| 2026-09 | 1.0 | First PRD: core pipeline plus the collaboration suite (#30–#36). |
