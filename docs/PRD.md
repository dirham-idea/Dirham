# Derham — Product Requirements Document

| | |
|---|---|
| **Product** | Derham: AI-assisted contract lifecycle management (CLM) |
| **Version** | 4.8 |
| **Last updated** | 2026-12-28 |
| **Source of truth** | This file defines **what** Derham must do. **Progress lives only in GitHub issues** (open = to do, closed = done). This PRD never tracks issue or implementation status. If an issue and this PRD disagree, this PRD wins until someone updates it. |
| **Repo** | `wailbentafat/Contract-Lifecycle-Management` |

> **How to use this document (humans and agents).** Every requirement has a stable ID (`FR-<AREA>-NN`, `NFR-NN`) that is never renumbered. Issues, commits, PRs and tests cite these IDs.
>
> - **Acceptance criteria** use the EARS pattern: `WHEN <trigger> THE SYSTEM SHALL <behavior>`.
> - **This file holds requirements only: no statuses, no issue links.** To see what's done or planned, look at the GitHub issues that cite a requirement ID (`gh issue list --search "FR-AI-07"`).
> - **Edit this file only when a requirement itself changes** (new, reworded, or dropped), and add a line to the [Changelog](#16-changelog). Finishing an issue does *not* require a PRD edit.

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
13. [Roadmap & milestones](#13-roadmap--milestones)
14. [Success metrics](#14-success-metrics)
15. [Open questions](#15-open-questions)
16. [Changelog](#16-changelog)

---

## 1. Summary

Derham takes a contract from upload to a signed decision:

1. It reads the document (DOCX, PDF, scan or pasted text).
2. It breaks the text into numbered clauses and classifies the contract type.
3. It checks those clauses against the organization's own policy library and produces scored, cited findings.
   - 3b. It checks the clauses against the **law in force** in the contract's jurisdiction (Algeria first), and every legal finding quotes the article it relies on. The law check is done by **domain specialists**, each scoped to one field of law, coordinated per clause.
4. It gives a team a real review workflow: comments, @mentions, a reviewer's sign-off, a tamper-evident activity log, and conflict-safe editing.

Derham is local-first. The AI runs on a self-hosted model (Ollama) rather than a metered API.

## 2. Problem & context

Legal, procurement and finance reviewers negotiate contracts under time pressure. Today that means reading every clause by hand, checking it against policy documents kept somewhere else, and running the review over email with PDF attachments. Three things go wrong:

- **Missed risk.** Unlimited liability, one-sided termination or a missing indemnity gets through because nobody compared the clause with the policy.
- **No shared state.** Nobody knows who reviewed what, which version is current, or whether the latest edit overwrote a colleague's.
- **Untrustworthy tooling.** A generic AI tool gives a vague "looks fine". Nothing traces it back to your own policies, and it fails silently.

The business model (segments, pricing, partnerships, go-to-market) lives in `docs/BUSINESS.md`; this PRD stays requirements-only.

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
| G-7 | A reviewer sees which clauses break, or are weakened by, the applicable law, with the article quoted verbatim in Arabic and French, and never an invented citation. |
| G-8 | Each clause is analysed by the specialist(s) of the field(s) of law it belongs to, and the reviewer sees one report per field, with honest coverage. |
| G-9 | Across negotiation rounds, the owner sees what each new version fixed, kept, broke or slipped in, against their own decisions and requirements, and every decision is attributable. |

## 4. Non-goals

Agents must **not** build these unless this section is changed first:

- ~~N-1 Real-time co-editing (character-level merge, CRDT or OT)~~ **Superseded (v3.3, FR-COL-08..10).** Product direction changed: Derham now supports live CRDT-based co-editing of contract content with real collaborator cursors, replacing the plain-text editor. FR-COL-07's stale-version conflict prompt (#81) remains for the reconnect/offline-edit case, which CRDT sync alone doesn't cover. Still out of scope: office-suite-grade rich-text OT (tables, images, complex formatting) — the collaborative editor covers the existing plain-text/lightweight-markdown contract body only.
- ~~N-2 E-signature capture~~ **Superseded (v3.2, FR-SIGN).** Product direction changed: Derham now captures a real signature (drawn or typed) as part of the `signed` transition. See §8.13.
- **N-3 Legal advice.** Findings, including law-based findings (FR-LAW), are decision support prepared for a lawyer. The UI SHALL NOT present them as a legal opinion, and every law-findings view SHALL show that a qualified lawyer makes the decision.
- **N-4 Blockchain anchoring as a shipped claim.** Never show a "Blockchain Verified" claim that isn't real. Anchoring is optional future work (FR-AUD-05) and must never be shown unless it has actually been verified.
- **N-5 Multi-currency, tax or usage-metered billing.** Billing is in DZD only, through a local Algerian gateway (FR-BILL-04).
- **N-6 Mobile-native apps** (App Store / Play Store binaries). The web app SHALL stay responsive and installable as a PWA (FR-PWA); a PWA is the web app, not a native client.
- **N-7 Fabricated social proof.** The landing page SHALL NOT show partner logos, testimonials, customer counts or metrics that are not real and verifiable.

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
| **Law pack** | A versioned set of law source files (one per law, articles copied from the Journal Officiel) imported together into the law library. Global, not org-scoped, read-only to users. |
| **Segment** | The kind of organization: `law_firm`, `enterprise` or `sme`. Sets defaults, never permissions. |
| **Owner** | The party that wants the contract and imposes its terms. Its Editors record decisions on findings and requirements for the next version (FR-REV-05, FR-REV-06). |
| **Review round** | One negotiation step: a new version of a contract compared with the previous one, its findings reconciled with the owner's decisions and its changes checked against the owner's requirements (§8.21). |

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

| ID | Requirement |
|---|---|
|  FR-PIPE-01 | THE SYSTEM SHALL accept a contract as a file (PDF, DOCX, DOC, JPG, PNG, WEBP, HEIC, BMP, TIFF; ≤ 50 MB) or as pasted text, and store the original file in MinIO under a generated UUID key. |
|  FR-PIPE-02 | WHEN a contract is uploaded THE SYSTEM SHALL create it immediately in `draft` and defer extraction and compliance to background jobs. |
|  FR-PIPE-03 | THE SYSTEM SHALL run jobs through NATS JetStream in a separate worker process, one job at a time, with ack heartbeats, `max_deliver=3`, and a job counted as stale after 15 minutes without progress. |
|  FR-PIPE-04 | THE SYSTEM SHALL expose job progress by polling (`GET /jobs/{id}`) and by SSE (`GET /jobs/{id}/stream`). |
|  FR-PIPE-05 | WHEN a job crashes THE SYSTEM SHALL set `processing_failed` (never `rejected`) and offer `POST /contract/{id}/retry`. |
|  FR-PIPE-06 | THE SYSTEM SHALL expose one consolidated treatment state per contract (`GET /contract/{id}/treatment-status` → extraction and compliance each `pending/running/done/failed/stale`, `treated`, `next_action`). The UI SHALL NOT infer treatment from null fields. |
|  FR-PIPE-07 | WHEN a user opens an untreated or failed contract THE SYSTEM SHALL show "Run treatment" or "Retry", which chains extract → compliance with live progress and updates the page without a reload. |
|  FR-PIPE-08 | THE SYSTEM SHALL let the contracts list and dashboard filter and badge contracts as treated or untreated. |
|  FR-PIPE-09 | WHEN compliance completes THE SYSTEM SHALL set the business status to `under_review` at most. `approved`, `rejected` and `signed` SHALL come only from a human, through the status endpoint or the approval workflow (FR-COL-06). |
|  FR-PIPE-10 | Every contract- and job-scoped endpoint (`GET /contract/`, `GET /contract/{id}`, `/file`, `/extract-clauses`, `/compliance-check`, `/retry`, `PUT /{id}/status`, `/jobs/{id}` and `/stream`, `/presence/*`, `PUT /comments/{id}/resolve`) SHALL check the caller's role in the contract's org: Viewer to read, Editor to run or edit, and a status change SHALL follow FR-PIPE-09. The list SHALL return only the caller's orgs. Contracts without `org_id` SHALL NOT bypass the check. |
|  FR-PIPE-11 | WHEN clause extraction completes with zero clauses THE SYSTEM SHALL mark the extraction stage `failed` (never `done`) with a clear error, and SHALL NOT advance the contract's business status — an empty result is a failure, not a treated contract with nothing in it (NFR-01). |

### 8.2 Extraction & segmentation — `FR-EXT`

| ID | Requirement |
|---|---|
|  FR-EXT-01 | THE SYSTEM SHALL parse DOCX directly and try digital text extraction on PDFs first. |
|  FR-EXT-02 | WHEN a page has no usable text layer THE SYSTEM SHALL fall back to OCR via the NVIDIA NIM `nemoretriever-ocr` endpoint. |
|  FR-EXT-03 | THE SYSTEM SHALL segment text into hierarchical clauses (`clause_id`, `heading`, `level`, `text`) for LTR and Arabic/RTL numbering. |
|  FR-EXT-04 | THE SYSTEM SHALL classify each contract into exactly one of: Credit Facility, Security, Islamic Finance, Real Estate, Employment, Commercial, Procurement. A category the user set is never overwritten. |
|  FR-EXT-05 | WHEN OCR or parsing fails THE SYSTEM SHALL fail the upload or job with a typed error. It SHALL NOT store the error message as contract content. |

### 8.3 Compliance & risk — `FR-COMP`

| ID | Requirement |
|---|---|
|  FR-COMP-01 | THE SYSTEM SHALL run two specialist agents (general compliance, and tariff/financial risk) one after the other, with a 150 s cap each. |
|  FR-COMP-02 | WHEN the user selects policies THE SYSTEM SHALL retrieve those policies' clauses from Qdrant (filtered by `template_id`), inject them as the agents' source of truth, and cite the user-facing policy name in `policy_violations`. |
|  FR-COMP-03 | THE SYSTEM SHALL roll results up into an overall score, counts by severity, missing critical clauses, an executive summary, a recommendation (approve / review) and required actions, and SHALL persist all of them on the contract (not only on the job). |
|  FR-COMP-04 | WHEN every agent fails or times out THE SYSTEM SHALL fail the job. |
|  FR-COMP-05 | WHEN any single agent fails THE SYSTEM SHALL record that agent as failed and exclude it from the score. It SHALL NOT contribute `score=1.0` or empty findings. |
|  FR-COMP-06 | WHEN a clause or the contract content changes after extraction or compliance ran (clause regeneration, or `PUT /contract/{id}` with `content`) THE SYSTEM SHALL mark the results `stale` and never keep showing the old clauses or passing score as current. WHEN a new version is uploaded (FR-REV-01) the previous version's analysis SHALL be kept as history (FR-REV-02), not discarded. |
|  FR-COMP-07 | THE SYSTEM SHALL decide whether to wire the deterministic rule engine (`services/rule_engine.py`: unlimited liability, one-sided termination, missing indemnity) into compliance, or delete it. |
|  FR-COMP-08 | BEFORE a policy finding is stored THE SYSTEM SHALL verify in code that each cited policy, and each cited policy clause, was in the context sent to the agent, and that each affected `clause_id` exists in the contract. Citations that fail SHALL be removed. A finding left with no valid policy citation SHALL be stored as `unsourced` and shown as such, never as a policy violation. Counts SHALL be recorded on the job and the contract. |
|  FR-COMP-09 | THE SYSTEM SHALL store a contract's **jurisdictions**: governing law, parties' countries, place of performance and forum/arbitration seat, each with the source `clause_id` or `absent`. An Editor can edit them, and a value a user set is never overwritten. WHEN a policy check runs without an active policy for a detected jurisdiction THE SYSTEM SHALL report the coverage gap on the result and SHALL NOT recommend `approve`. |

### 8.4 Policy library — `FR-POL`

| ID | Requirement |
|---|---|
|  FR-POL-01 | THE SYSTEM SHALL let users create, edit and delete policies: named clauses with optional numeric limit and mandatory flag, a country, a policy type, and a `draft → active → archived` lifecycle. |
|  FR-POL-02 | WHEN a policy is saved THE SYSTEM SHALL re-embed its clauses into Qdrant with the model FR-LAW-01 names (`bge-m3`, 1024-dim dense + sparse; was `nomic-embed-text`, 768-dim). |
|  FR-POL-03 | THE SYSTEM SHALL support search and facets by field and country, and an "Add policies" dialog (no separate discovery tab) to import matching active policies from the catalog into "my library" under a custom name. |
|  FR-POL-04 | THE SYSTEM SHALL enforce ownership on the server. Client-sent `created_by` is ignored. |
|  FR-POL-05 | WHEN a user searches the "Add policies" dialog by field and country THE SYSTEM SHALL run a grounded web discovery job (search → fetch → LLM draft → verify): every candidate policy SHALL cite a `source_url` that was actually fetched, and candidates citing anything else SHALL be dropped before the caller ever sees them. Selected candidates SHALL be added in one step via a bulk-create endpoint, always as `draft` so they are reviewed before a compliance check can use them (FR-POL-01's lifecycle). A search or LLM failure SHALL surface as a retryable error, never an empty list (NFR-01). |
|  FR-POL-06 | Web discovery SHALL fetch candidate sources **only** from a per-jurisdiction allowlist of official hosts (configuration, e.g. `DZ: joradp.dz, *.gov.dz, mjustice.dz`; `FR: legifrance.gouv.fr`; `DE: gesetze-im-internet.de`; `EU: eur-lex.europa.eu`). It SHALL read HTML and PDF sources, and SHALL select the relevant passages of a long text instead of truncating it. WHEN no allowed source is found THE SYSTEM SHALL say so explicitly ("no official source found"), never fall back to a non-official host. |
|  FR-POL-07 | Every discovered policy clause SHALL store a **verbatim source excerpt**, an article reference when the source has one, the source URL and the retrieval date, next to its paraphrase. BEFORE a candidate is shown THE SYSTEM SHALL verify in code that the normalized excerpt occurs in the fetched source text, and SHALL drop the clauses that fail. The review dialog SHALL show the excerpt next to the paraphrase. |

### 8.5 AI assistance & model layer — `FR-AI`

| ID | Requirement |
|---|---|
|  FR-AI-01 | WHILE a user edits contract text THE SYSTEM SHALL stream 3–5 typed, scored clause suggestions (`add / modify / improve …`). |
|  FR-AI-02 | THE SYSTEM SHALL build every model through one factory (`get_model(role, reasoning)`) that honors `LLM_PROVIDER ∈ {ollama, brev, openai-compatible (groq, vllm, lmstudio, openrouter), openai, anthropic, google}`. No agent constructs `Ollama(...)` directly. |
|  FR-AI-03 | THE SYSTEM SHALL remove the stub `gemini_pro_connector` and the unauthenticated `/agno` AgentOS mount from the production path. |
|  FR-AI-04 | WHEN the model is unreachable, times out, or returns invalid output THE SYSTEM SHALL raise a typed error (`LLMUnavailable`, `LLMTimeout`, `LLMInvalidOutput`) that maps to 502/504 with a machine-readable code. Suggestions SHALL NOT silently return `[]`. |
|  FR-AI-05 | THE SYSTEM SHALL expose `GET /health/llm` (provider, model, embed model, reachability, Qdrant, and the primary/fallback/active provider breakdown). The UI SHALL disable AI actions, with an explanation, while it is unhealthy. |
|  FR-AI-06 | THE SYSTEM SHALL apply the same timeout and `think: False` hardening to the segmenter as to the other agents. |
|  FR-AI-07 | WHEN a user regenerates a clause THE SYSTEM SHALL show an old-vs-new diff with **Confirm & Save / Discard**, persist it only on confirm via `PATCH /contract/{id}/clauses/{clause_id}`, bump the version, log activity, and mark compliance stale. Discard SHALL NOT write anything. |
|  FR-AI-08 | The Copilot panel SHALL show only backend data: the clause's real findings (from `risks[].affected_clauses`) and backend-generated rewrites. No local heuristics, invented risk levels or fake progress delays (`lib/ai-copilot-engine.ts` removed). |
|  FR-AI-09 | THE SYSTEM SHALL log per-agent latency, model and errors with structured logging, not `print()`. |
|  FR-AI-10 | THE SYSTEM SHALL provide an AI Chat (`POST /chat/stream`, SSE `token`/`tool_call`/`error`/`done`) run as a tool-calling loop inside the backend (`services/chat_agent.py`) against the active LLM provider. Every tool (`list_my_contracts`, `get_contract`, `search_clauses`, `search_policies`) SHALL execute as the logged-in caller through the same access checks as the REST API (`services/mcp_tools.py`); a refused or invalid tool call SHALL go back to the model as an error, never as data. Answers SHALL be grounded in tool results from the same turn, and the chat SHALL keep no memory across sessions. |
|  FR-AI-11 | WHEN `LLM_PROVIDER=brev` THE SYSTEM SHALL send every agent and streaming call to the Brev vLLM endpoint, with per-call reasoning effort, and WHEN it is unreachable SHALL fall back automatically to `LLM_FALLBACK_PROVIDER` (default local Ollama), logging each switch. With no fallback available it SHALL raise `LLMUnavailable`. Model reasoning SHALL never be stored or shown as a result. |
|  FR-AI-12 | THE SYSTEM SHALL provide Brev lifecycle commands (`brev-env/-up/-tunnel/-status/-smoke/-down`), GPU profiles (`a6000`, `a100`, `h100`), an idle guard (`BREV_IDLE_MINUTES`, default 30; `BREV_MAX_HOURS`, default 12) and a local spend ledger checked against `BREV_BUDGET_USD`. |

### 8.6 Auth & onboarding — `FR-AUTH`

| ID | Requirement |
|---|---|
|  FR-AUTH-01 | THE SYSTEM SHALL authenticate with email and password over httpOnly JWT cookies (30 min access, 7 day refresh). |
|  FR-AUTH-02 | WHEN a user without an org uploads for the first time THE SYSTEM SHALL create their org automatically. |
|  FR-AUTH-03 | WHEN an invited email registers THE SYSTEM SHALL attach it to the inviting org automatically. |

### 8.7 Collaboration suite — `FR-COL`

| ID | Requirement |
|---|---|
|  FR-COL-01 | THE SYSTEM SHALL scope every contract to an org and rank roles Admin > Editor > Viewer, so that a "≥ Editor" check also admits Admins. |
|  FR-COL-02 | Admins SHALL bulk-invite by email (members are added now, or later as pending invites), change roles, and remove members. An org SHALL never be left with zero Admins. |
|  FR-COL-03 | Members SHALL comment on a contract or on a specific clause, and resolve threads. Only the author can delete a comment. |
|  FR-COL-04 | THE SYSTEM SHALL keep a per-contract activity feed in which every entry stores `SHA-256(prev_hash + fields)`. `GET /activity/verify` (Admin) SHALL report the first broken entry. |
|  FR-COL-05 | THE SYSTEM SHALL deliver in-app notifications for @mentions (only to users with access), status changes, role changes, reviewer assignment and decisions. It SHALL check stored preferences *before* creating a notification. |
|  FR-COL-06 | An Editor SHALL assign a reviewer. Only that reviewer SHALL decide (approve / request changes, with an optional note), and only once **per contract version** (FR-REV-08). This decision is separate from the AI status. |
|  FR-COL-07 | WHEN a save carries a stale `version` THE SYSTEM SHALL reject it with 409 (`current_version`, plus the current content so the caller can resolve without reloading blind). THE SYSTEM SHALL show live edit presence over SSE. This covers the reconnect/offline-edit case; while a session is live in the collaborative editor (FR-COL-08), concurrent edits merge automatically and this conflict path does not fire. |
|  FR-COL-08 | THE SYSTEM SHALL support real-time collaborative editing of a contract's content: multiple connected editors' changes SHALL merge automatically (CRDT) without a conflict prompt, replacing the plain-text editor with a CRDT-bound editor. |
|  FR-COL-09 | THE SYSTEM SHALL show each connected collaborator's live cursor position and selection (name and a distinct color) via the CRDT awareness protocol. |
|  FR-COL-10 | A live collaborative session SHALL still produce a `ContractVersion` snapshot (FR-AUD-02) at each save checkpoint (autosave or explicit save), preserving version history and the real content hash/diff/author — collaborative editing changes *when* a save happens, not what a save records. |

### 8.8 Contract detail page — `FR-UI`

| ID | Requirement |
|---|---|
|  FR-UI-01 | THE SYSTEM SHALL show a sticky header with title, status badge, version, score ring and working actions (Submit, Approve, Reject, Mark signed, Run/Retry treatment). |
|  FR-UI-02 | THE SYSTEM SHALL show a stable 4-card metric row with skeletons and guided empty states, with no layout shift between treated and untreated contracts. |
|  FR-UI-03 | Clause preview counts SHALL be correct (preview N of total, plus a link). Risks SHALL be filterable by severity and deep-link to the clause. Clauses SHALL be searchable. |
|  FR-UI-04 | THE SYSTEM SHALL use the same 8000-character suggestion cap in the edit tab as in the write flow (currently 1200). |
|  FR-UI-05 | Loading and error states SHALL offer retry. There SHALL be no dead buttons: anything unavailable is disabled with a tooltip. |

### 8.9 Settings — `FR-SET`

| ID | Requirement |
|---|---|
|  FR-SET-01 | Notification preferences SHALL persist and gate delivery. |
|  FR-SET-02 | The Team tab SHALL be data-driven (real members, invites, roles). |
|  FR-SET-03 | Preferences (language, timezone) and Contract Defaults (default policy from real active policies, approval workflow, retention > 0, Admin-only) SHALL persist via `GET/PATCH /settings` and be honored in the create flows. |
|  FR-SET-04 | The "This is only a demo page." footer (now on `/profile`) SHALL be removed once the page is wired. |

### 8.10 Audit trail — `FR-AUD`

| ID | Requirement |
|---|---|
|  FR-AUD-01 | THE SYSTEM SHALL record an attributable event for every meaningful action (contract/clause/policy/compliance/comment/approval/settings/billing changes, login). Writing the event SHALL NOT block the request, and a failure to write it SHALL raise an alert. |
|  FR-AUD-02 | THE SYSTEM SHALL offer `GET /contracts/{id}/versions` with real versions (content hash, author, diff summary), shown in a Versions tab. |
|  FR-AUD-03 | THE SYSTEM SHALL offer an org-level audit page with filters and CSV export, gated by role. |
|  FR-AUD-04 | Audit writes SHALL add < 100 ms p95 to a contract update. Lists SHALL be paginated. |
|  FR-AUD-05 | *(Optional)* THE SYSTEM SHALL batch-anchor hash roots (Hyperledger Fabric or a documented timestamping fallback) and SHALL display "anchored" only when verified. |

### 8.11 Integrations — `FR-INT`

| ID | Requirement |
|---|---|
|  FR-INT-01 | THE SYSTEM SHALL send signed outbound webhooks (`contract.approved`, `compliance.completed`) with retries and a delivery log. |
|  FR-INT-02 | THE SYSTEM SHALL provide a HubSpot connector first (OAuth, push approved contract plus compliance summary, manual and auto sync). |
|  FR-INT-03 | THE SYSTEM SHALL provide a Salesforce connector, then inbound prefill and two-way sync. |
|  FR-INT-04 | Credentials SHALL be encrypted per org and never sent to the frontend. |
|  FR-INT-05 | THE SYSTEM SHALL let another application deposit finished PDFs with a per-org API key (`POST /vault/documents`) and read the exact bytes back (`GET /vault/documents/{id}/file`). It SHALL refuse a file that does not match the SHA-256 sent with it, SHALL treat a repeated deposit as the same document, and SHALL return an error rather than a file that no longer matches its fingerprint. The key is shown once, stored only as a hash, and revocable by an Admin. |

### 8.12 Billing — `FR-BILL`

| ID | Requirement |
|---|---|
|  FR-BILL-01 | THE SYSTEM SHALL support the payment gateway's hosted checkout, a billing portal where the gateway offers one, and webhook-driven `Subscription` state with idempotent `PaymentEvent`s. |
|  FR-BILL-02 | THE SYSTEM SHALL gate plans on the server. An over-limit action returns 402/403 `upgrade_required`, which the UI renders as a paywall. |
|  FR-BILL-03 | Return pages SHALL reconcile via `GET /billing/subscription` and SHALL NOT trust query parameters. |
|  FR-BILL-04 | THE SYSTEM SHALL take payments in DZD through a local Algerian gateway supporting CIB and Edahabia cards, with webhook-driven, idempotent subscription state (same rules as FR-BILL-01/03). Enterprise plans are invoiced offline and activated by an operator. |

### 8.13 Signing & document export — `FR-SIGN`

| ID | Requirement |
|---|---|
|  FR-SIGN-01 | WHEN an Editor or Admin moves an `approved` contract to `signed` THE SYSTEM SHALL require a captured signature (drawn on a canvas, or typed and rendered) from the signer. THE SYSTEM SHALL store the signature image, the signer's identity, and a timestamp immutably alongside that transition — once captured, a signature SHALL NOT be edited or replaced. |
|  FR-SIGN-02 | THE SYSTEM SHALL let a user export a contract as a paginated PDF containing its content, key metadata (title, version, status), and — once `signed` — the captured signature block with signer name and timestamp. |

### 8.14 Legal engine & law library — `FR-LAW`

Design: [`docs/superpowers/specs/2026-12-18-legal-engine-design.md`](superpowers/specs/2026-12-18-legal-engine-design.md).

| ID | Requirement |
|---|---|
|  FR-LAW-01 | THE SYSTEM SHALL embed law articles and policy clauses with a multilingual model (`bge-m3`, dense + sparse) so Arabic, French and English text retrieve each other. Embedding and reranking SHALL be served next to the LLM; when unreachable THE SYSTEM SHALL raise `LLMUnavailable`, never return an empty retrieval. Supersedes FR-POL-02's `nomic-embed-text` model. |
|  FR-LAW-02 | THE SYSTEM SHALL retrieve by hybrid search (dense + sparse fused with RRF), rerank with a multilingual reranker, and keep only results above a configurable score threshold. Law retrieval SHALL be scoped per law domain (FR-FIELD-04), not per document category. |
|  FR-LAW-03 | THE SYSTEM SHALL store the law graph in Neo4j: jurisdictions, laws (with Journal Officiel reference and `source_url`), versioned articles, topics, and `REFERS_TO`, `AMENDED_BY`, `REPEALED_BY`, `COVERS` relations. Neo4j SHALL be reachable only on the internal network. |
|  FR-LAW-04 | THE SYSTEM SHALL ship an Algerian law library (Labour law 90-11, Civil Code contracts book, Commercial Code, personal data law 18-07), imported article by article from official sources by an idempotent importer. Every article SHALL store the official `source_url`; no article text SHALL be generated. |
|  FR-LAW-05 | WHEN a compliance check runs THE SYSTEM SHALL retrieve law for the contract's jurisdiction alongside the selected policies, expand it through the graph to the version in force plus referenced articles, and SHALL NOT cite a repealed or superseded article as current. Law is retrieved per law domain, for the clauses routed to it (FR-FIELD-02, FR-FIELD-04). |
|  FR-LAW-06 | THE SYSTEM SHALL validate every citation after the LLM: the cited article SHALL be one that was retrieved for that clause and its quote SHALL match the stored text; failing citations SHALL be dropped and counted, never shown as real. |
|  FR-LAW-07 | THE SYSTEM SHALL evaluate numeric limits stated in law (e.g. trial or notice period) deterministically in the rule engine and report them as findings with their article citation. Resolves FR-COMP-07 (wire the rule engine). |
|  FR-LAW-08 | THE SYSTEM SHALL show each finding's cited article (law, number, quote in its original language, JO reference, in-force date, source link) and a contract "Law" tab rendering the graph slice the check used. |
|  FR-LAW-09 | WHEN no law in the library covers the contract's jurisdiction or category THE SYSTEM SHALL report "not covered by the law library", never a compliant result or an empty finding list (NFR-01). A foreign governing law gives **partial** coverage, not none (FR-LAW-16). A law-agent failure follows FR-COMP-05. |
|  FR-LAW-10 | THE SYSTEM SHALL ship an evaluation harness that runs the law pipeline on a lawyer-annotated gold set and reports precision, recall and citation accuracy per law pack. It is an operator command, not a CI test (NFR-10). |
|  FR-LAW-11 | The AI Chat (FR-AI-10) SHALL get `search_law(query, category?, date?)` and `get_law_article(article_id)` tools over the law library. WHEN it answers a legal question THE SYSTEM SHALL cite only articles returned by those tools in that session, and SHALL run every cited quote through the FR-LAW-06 check before the answer is shown, dropping unverified citations visibly. |
|  FR-LAW-12 | WHEN a new law-pack version is imported THE SYSTEM SHALL compute the changed, added and repealed articles, find each org's contracts whose findings or retrieved articles reference them, notify the org's editors (FR-COL-05), and mark those contracts' law check `stale` with a "law changed" reason. Proposed clause updates go through FR-AI-07 (diff, confirm). |
|  FR-LAW-13 | WHEN a contract is treated THE SYSTEM SHALL extract a typed `ContractFacts` record for its category (e.g. employment: probation length, weekly hours, notice period, non-compete duration and scope; all: governing law, competent court, penalty amounts, interest rate, parties' capacity), each fact linked to the `clause_id` it came from or marked `absent`. Presence and numeric law rules (FR-LAW-07) SHALL be evaluated from these facts. |
|  FR-LAW-14 | THE SYSTEM SHALL run a legal-reasoning agent per clause that receives **only** the articles retrieved for it and returns, through `structured_content`, a verdict `∈ {void, reducible_by_judge, missing_mandatory, deviation_allowed, ok}`, the `article_id`, a verbatim quote, an explanation and a proposed replacement clause, applied only through the regenerate → diff → confirm flow (FR-AI-07). Articles SHALL carry `nature ∈ {imperative, suppletive}` in the library, and a deviation from a `suppletive` article SHALL NOT be reported as a violation. Every law finding (legal reasoning, checklist) SHALL also be shown in Arabic: verdict, explanation, the article quote taken from its official Arabic text (never a translation of the law), and the proposed wording when the clause is not in Arabic. |
|  FR-LAW-15 | THE SYSTEM SHALL check each contract against its category's **mandatory-elements checklist** (from the law pack) and report every missing element as `missing_mandatory` with its article. |
|  FR-LAW-16 | WHEN a contract's governing law is foreign but the contract is connected to a covered jurisdiction (a party established there, or performance there) THE SYSTEM SHALL still check the articles that the law pack marks as **overriding** (applicable whatever law the parties chose), report coverage as `partial`, and name the governing law that is not covered. The `overriding` flag SHALL be set by the pack's legal reviewer, never by the LLM. |
|  FR-LAW-17 | The AI Chat (FR-AI-10) SHALL be one assistant for the caller's contracts and for the law: besides its contract and policy tools it SHALL answer general questions about the law of the jurisdiction from the FR-LAW-11 tools and the Journal Officiel corpus only, with the same citation check. It SHALL answer in the user's language, SHALL say "the law library does not cover this" rather than answer from memory, and SHALL state that its answers are decision support, not legal advice (N-3). There is no separate law chat. |
|  FR-LAW-18 | WHEN a law citation is shown (chat sources, finding citations, the contract's Law tab) THE SYSTEM SHALL let the user open the real page of the Journal Officiel issue that published the cited wording: the backend fetches that issue's PDF from the official host only (`JO_PAGE_HOSTS`, https, no redirects), caches it, renders the page as an image and highlights the quoted words where the page's text layer contains them. WHEN the quote cannot be located (e.g. a scan without text) THE SYSTEM SHALL say so on the viewer, never highlight something else. An unreachable official host is an error with a link to the PDF, never a blank page. |
|  FR-LAW-19 | *Dropped (2026-12-18): no lawyer directory. Dirham Avocat, the lawyer's own phone app, replaces it.* |

### 8.15 On-premise deployment — `FR-DEP`

| ID | Requirement |
|---|---|
|  FR-DEP-01 | THE SYSTEM SHALL install on a customer's own server with no outbound internet (air-gapped): images shipped as an offline bundle, models pre-pulled, one install command. |
|  FR-DEP-02 | In on-prem mode every model call SHALL go to a customer-hosted endpoint (Ollama or vLLM through the existing `openai-compatible`/`brev` provider path). Features that need the internet (FR-POL-05 web discovery, hosted OCR) SHALL be disabled with an explanation, never fail silently. |
|  FR-DEP-03 | THE SYSTEM SHALL offer a self-hosted OCR path for scans, so on-prem does not depend on hosted NVIDIA NIM. |
|  FR-DEP-04 | Law packs SHALL be updatable offline from a versioned, checksummed bundle, and the version in use SHALL be shown on each law finding. |

### 8.16 Drafting — `FR-DRAFT`

| ID | Requirement |
|---|---|
|  FR-DRAFT-01 | THE SYSTEM SHALL let a user create a contract from a **law-pack template** (first: CDD, CDI, service agreement, commercial lease) by filling a typed form. |
|  FR-DRAFT-02 | Each generated clause SHALL record the `article_id`s it is built on. The draft SHALL be saved as a normal `draft` contract and run through the full law check (FR-LAW) before it can be submitted for review. |
|  FR-DRAFT-03 | Form values that break a law rule (e.g. probation above the legal maximum) SHALL be rejected at form level with the article, before any LLM call. |

### 8.17 Public procurement — `FR-PROC`

| ID | Requirement |
|---|---|
|  FR-PROC-01 | THE SYSTEM SHALL accept a **tender file** (cahier des charges) and extract a typed requirements checklist: submission deadline, required documents, guarantees (amounts, validity), eligibility criteria and evaluation criteria, each linked to its source passage. |
|  FR-PROC-02 | THE SYSTEM SHALL check a **bid file** (several documents) against that checklist and against the procurement law pack (Loi 23-12 and its implementing texts), reporting each requirement as `met / missing / insufficient / unclear` with the source passage in both documents. |
|  FR-PROC-03 | A bid check SHALL never report "ready to submit" while any requirement is `missing`, `insufficient` or `unclear` (NFR-01). |

### 8.18 Segments, onboarding & plans — `FR-ONB`, `FR-PLAN`, `FR-LAND`

| ID | Requirement |
|---|---|
|  FR-ONB-01 | WHEN a user creates an org THE SYSTEM SHALL ask what kind of organization it is: `law_firm`, `enterprise` (bank, large company legal team, public body) or `sme` (small business, startup, freelancer). It is stored on the org and changeable by an Admin in Settings. |
|  FR-ONB-02 | The segment SHALL set defaults only (home dashboard focus, suggested plan, default contract categories, highlighted features). It SHALL NOT bypass role or plan checks. |
|  FR-PLAN-01 | THE SYSTEM SHALL define plans server-side: **Free** (sme: drafting and a limited number of checks per month), **Pro** (law_firm: per seat, unlimited checks, law chat, law change alerts) and **Enterprise** (enterprise: on-prem licence, procurement, yearly law-pack subscription, priced on quote). Limits are enforced per FR-BILL-02. |
|  FR-LAND-01 | The landing page SHALL present the three segments (law firms, enterprises, SMEs) with what Derham does for each, and the plans with real prices, each linking to a register flow that preselects the segment (FR-ONB-01). It SHALL follow N-7. |

### 8.19 PWA & scanning — `FR-PWA`

| ID | Requirement |
|---|---|
|  FR-PWA-01 | The web app SHALL be an installable PWA on desktop (Chrome/Edge) and mobile: a real manifest (name, Derham icons, theme), a service worker that caches the app shell only, and an install prompt. Contract data and API responses SHALL NOT be cached by the service worker (NFR-02). |
|  FR-PWA-02 | WHEN offline THE SYSTEM SHALL show an offline screen, never stale contract data presented as current. |
|  FR-PWA-03 | THE SYSTEM SHALL let a user **scan** a paper contract with the device camera: capture several pages, auto-crop and deskew, reorder or delete pages, then upload them as one multi-page document into the existing OCR path (FR-EXT-02). |

### 8.20 Law domains — `FR-FIELD`

| ID | Requirement |
|---|---|
|  FR-FIELD-01 | THE SYSTEM SHALL keep a **registry of law domains**. Each domain has a slug, a name, its law packs, its facts schema, its rules, its mandatory-elements checklist and its retrieval scope. A **base domain** (general contract law, Code civil) SHALL apply to every clause. Adding a domain SHALL be done through data (packs and configuration), not new pipeline code. |
|  FR-FIELD-02 | WHEN a contract is treated THE SYSTEM SHALL route **each clause** to one or more domains: deterministic signals first (explicit law references, per-domain keywords), then one batched LLM classification with a confidence score. A clause below the confidence threshold SHALL be sent to every candidate domain. The routing plan (clause → domains, confidence, reason) SHALL be stored and shown to the reviewer, and clauses routed to no specialist domain SHALL be reported. A routing failure SHALL raise a typed error, never fall back silently to base-only analysis (NFR-01). |
|  FR-FIELD-03 | The coordinator SHALL be a coded workflow with a fixed, testable sequence. An LLM SHALL only be used inside bounded steps (classification, fact extraction, reasoning, summary), never to decide which steps run. |
|  FR-FIELD-04 | Each domain SHALL receive **only** the clauses routed to it and **only** its own articles (filtered by domain, jurisdiction and version in force), and SHALL run its own facts, rules, reasoning and checklist (FR-LAW-13, FR-LAW-07, FR-LAW-14, FR-LAW-15, per domain). |
|  FR-FIELD-05 | `treatment-status` SHALL report a status per domain (`pending/running/done/failed/stale/not_covered`). A failed domain SHALL be retryable on its own, shown as failed and excluded from results (as FR-COMP-05), without hiding the other domains' results. |
|  FR-FIELD-06 | THE SYSTEM SHALL aggregate domain results only **after** citation verification (FR-LAW-06, FR-COMP-08). It SHALL merge duplicate findings, arbitrate conflicts between domains (an imperative article prevails over a suppletive one, the higher severity wins, and the conflict stays visible), report coverage per domain, and present **one result per domain**, never a single averaged legal score. A summary MAY be written by an LLM from verified findings only. Fixes SHALL only be proposed, and go through FR-AI-07. |
|  FR-FIELD-07 | THE SYSTEM SHALL detect **cross-domain risks** from facts combined across domains, through deterministic rules (first: a service or commercial agreement whose facts indicate subordination → risk of requalification as an employment contract). Each such risk SHALL cite the articles it relies on from each domain, and those citations SHALL be verified like any other. |
|  FR-FIELD-08 | *(Later)* THE SYSTEM SHALL group related documents into a **dossier** (base contract, annexes, amendments), analyse the consolidated version and report contradictions between documents. |

### 8.21 Review rounds — `FR-REV`

Principle: **the agent stays fully free, the follow-up stays human.** Each version is analysed from scratch and independently; the agent is never told what the owner decided. A separate, deterministic layer reconciles the analyses across versions and applies the owner's decisions.

| ID | Requirement |
|---|---|
|  FR-REV-01 | THE SYSTEM SHALL let an Editor upload a **new version** of an existing, not yet `signed`, contract (a file or pasted text). The previous file is kept, the contract version is bumped, extraction and compliance run again, and the new version is linked to the previous one as a new **review round**. A `signed` contract SHALL NOT get a new version: changes after signature are amendments (FR-FIELD-08). |
|  FR-REV-02 | THE SYSTEM SHALL store, for every contract version, a **snapshot of its clauses** (`clause_id`, heading, normalized text hash, text) and **the analysis that ran on it** (findings, score, law and policy results), instead of overwriting the previous analysis. |
|  FR-REV-03 | THE SYSTEM SHALL give every finding a **fingerprint** (normalized clause text hash + cited article or policy clause + finding type) and, after each check on a new version, reconcile it with the previous version's findings deterministically: `carried` (same clause text, same finding: the owner's decision is kept), `resolved` (clause changed and finding gone), `persisting` (clause changed and finding still there: the decision is to be given again), `regression` (a finding dismissed or resolved earlier is back), `new`, and `needs_review` (a cited article changed since the decision, FR-LAW-12). Clauses SHALL be matched by text similarity, not only by `clause_id`, so renumbering does not break the follow-up. |
|  FR-REV-04 | THE SYSTEM SHALL report every clause changed between two versions that answers **no** owner requirement and **no** open finding as an **unrequested change**, with the before/after text. |
|  FR-REV-05 | THE SYSTEM SHALL let the owner record a **decision** on each finding: `must_fix`, `acceptable`, `negotiate` or `false_positive`, with a justification required for `acceptable` and `false_positive`. A decision SHALL NOT change or hide the agent's verdict: a dismissed legal finding stays visible with "dismissed by X: reason" (NFR-01, N-3). Decisions SHALL be logged in the activity chain (FR-COL-04) and SHALL never be sent to the agent as instructions. |
|  FR-REV-06 | THE SYSTEM SHALL let the owner write **requirements for the next version** (structured: target clause or topic, expected outcome, optional numeric bound). On the next version a bounded agent SHALL rate each requirement `met / partial / not_met` with a verbatim quote from the new version. The quote SHALL be verified in code, and a requirement without a verified quote SHALL be `not_demonstrated`, never `met` (NFR-01). |
|  FR-REV-07 | THE SYSTEM SHALL produce a **round report** per new version: requirements met / partial / not met, findings by reconciliation status, unrequested changes, new risks. |
|  FR-REV-08 | A reviewer decision (FR-COL-06) SHALL apply to **one version**. A new version SHALL invalidate an earlier approval and move the contract back to `under_review`. An org setting MAY block approval while a critical finding of the current version has no owner decision. |

---

## 9. Non-functional requirements

| ID | Requirement |
|---|---|
|  NFR-01 **Truthfulness** | No code path SHALL turn an infrastructure or AI failure into a business outcome (`rejected`, `score=1.0`, empty findings or suggestions). |
|  NFR-02 **Tenancy** | Every read and write SHALL be scoped by `org_id`, with roles enforced on the server and ownership never taken from the client. |
|  NFR-03 **Secrets** | No secrets in git, the frontend bundle or logs. `.env` is untracked, and `.env.example` is the template. |
|  NFR-04 **Local-first** | The full stack SHALL run on one machine with `make setup && make up`. Hosted AI providers are optional. |
|  NFR-05 **Throughput** | One LLM job at a time per worker, which keeps the host from overheating. Throughput scales by adding workers or a separate GPU host, not by running jobs concurrently on one Ollama. Concurrency across law domains (FR-FIELD) is a per-provider setting: allowed on Brev/vLLM, which batches parallel requests, and kept at 1 on local Ollama. |
|  NFR-06 **Latency** | Suggestions: first streamed item < 10 s on the 7B model, < 3 s on Brev's `a100` tier. Compliance: < 5 min for a 30-clause contract on the 14B model, < 3 min on Brev's `a100` tier with `medium` reasoning. Extraction of 20 clauses: < 60 s on Brev's `a100` tier. The routed law analysis of a 30-clause contract over 2 domains SHALL stay within the compliance targets above. |
|  NFR-07 **Accessibility & responsiveness** | Keyboard reachable. Metric cards collapse to 2 columns on tablet. |
|  NFR-08 **CI safety** | Every PR SHALL pass `make check` (backend critical lint + import smoke test, frontend typecheck + build, compose config) and `make test`. |
|  NFR-10 **Tests** | Every backend change SHALL ship unit and/or integration tests (`backend/tests/`, real MongoDB, run in CI). LLM-dependent behavior is NOT tested; agents are stubbed at their boundary. The frontend has no tests by design. |
|  NFR-09 **i18n** | Clause extraction handles Arabic/RTL. The UI is English only for now, except that law findings are also shown in Arabic (FR-LAW-14). |
|  NFR-12 **Data residency** | In on-prem mode (FR-DEP) no contract text, embedding or log SHALL leave the customer's network. Relevant to Algeria's Loi 18-07 on personal data. |
|  NFR-11 **Cost** | $100 of NVIDIA Brev credits SHALL cover a 4-day to 1-week demo push using the default profiles. No profile SHALL include multi-GPU types or types above $3.30/hr. |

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
   ├── NVIDIA Brev      optional primary LLM — Qwen3.8-27B-FP8 via vLLM (a6000/a100/h100), auto-fallback to Ollama
   ├── Hermes Agent     AI Chat engine (optional service), reached only through the backend's own MCP bridge (/mcp-bridge)
   └── NVIDIA NIM       hosted OCR for scans
```

**AI Chat:** Hermes Agent (self-hosted, `ghcr.io/nousresearch/hermes-agent`) runs as its own container, driven over its OpenAI-compatible API server (`POST /v1/chat/completions`) by the backend's `POST /chat/stream` (FR-AI-10). Hermes is never trusted with unscoped data — its own `mcp_servers` config points at our backend's MCP bridge (`services/mcp_bridge.py`, mounted at `/mcp-bridge`), with `identity_header` forwarding a short-lived per-request identity token (`services/mcp_identity.py`) that the bridge re-verifies on every single tool call, the same way `require_contract_role` gates the REST API. Hermes's persistent cross-session memory and skill-authoring are disabled (config.yaml, `scripts/hermes/config.yaml.template`) — every chat session is stateless beyond its own turns.

**Model layer:** every agent is built through `services/llm.py`'s `get_model(role, reasoning)` factory (FR-AI-02), which honors `LLM_PROVIDER`. `role="primary"` (extraction, compliance) vs `role="fast"` (suggestions, classifier) only changes which Ollama/Brev model id is picked today; hosted providers use one configured model for both. Every `Agent(...)` is built via `agent_model_kwargs(role, reasoning)`, which adds agno's `FallbackConfig` so a Brev/hosted failure falls back to `LLM_FALLBACK_PROVIDER` (default Ollama) automatically (FR-AI-11).

| Role | Setting | Default | Where |
|---|---|---|---|
| Extraction and compliance agents | `OLLAMA_MODEL` (Ollama) / `BREV_LLM_MODEL` (Brev) | `qwen3:14b` / `qwen3.8-27b` | `services/segmenter.py`, `services/compliance_check.py` |
| Suggestions and classifier | `SUGGESTIONS_OLLAMA_MODEL` (Ollama) / `BREV_LLM_MODEL` (Brev) | `qwen2.5:7b` / `qwen3.8-27b` | `services/suggestions.py`, `segmenter.classify_category` |
| Embeddings (always Ollama, regardless of `LLM_PROVIDER`) | `OLLAMA_EMBED_MODEL` | `nomic-embed-text` (must be 768-dim) | `services/embedding.py` |
| Ollama endpoint | `OLLAMA_BASE_URL` (+ optional `OLLAMA_API_KEY`) | `http://host.docker.internal:11434` | every Ollama agent |
| Brev endpoint | `BREV_LLM_BASE_URL` / `BREV_LLM_API_KEY` | `http://host.docker.internal:8001/v1` (via `brev port-forward`) | every Brev agent |
| Per-call reasoning | `LLM_REASONING_{EXTRACTION,CLASSIFIER,SUGGESTIONS,COMPLIANCE,REGENERATION}` | `off`/`off`/`off`/`medium`/`low` | Brev only — ignored by Ollama |
| OCR | `NVIDIA_NIM_API_KEY` | — | `services/extractor.py` |

`LLM_PROVIDER ∈ {ollama, brev, openai-compatible, openai, anthropic, google}`; `openai-compatible` covers Groq/vLLM/LM Studio/OpenRouter via `GROQ_API_KEY`/`GROQ_MODEL`/`GROQ_BASE_URL`. Streaming suggestions (`/suggestions/generate/stream`) work with `LLM_PROVIDER ∈ {ollama, brev, openai-compatible}` — Ollama via the raw `ollama` client, the other two via `openai.AsyncOpenAI(stream=True)`.

**Constraints**

- **Python and backend:** Python 3.11 (`>=3.11,<3.12`), managed with `uv` only. Keep using Beanie ODM and agno 3.x; don't add a second agent framework.
- **Frontend:** managed with `pnpm@9` only (no npm or yarn lockfiles). Routes are file-based TanStack routes under `src/routes`; `routeTree.gen.ts` is generated, never hand-edited.
- **Jobs:** long AI work runs as a JetStream job, never inline in a request.
- **Status handling:** business status and pipeline state are separate. Never write `rejected` on a pipeline error.
- **Embeddings:** changing the embedding model or dimension means recreating the Qdrant collection and re-indexing every policy.
- **Category vs. law domain:** the contract category (FR-EXT-04, the type of document) and the law domain (FR-FIELD, the field of law) are two different axes. A category maps to default domains, and clause routing can add more.
- **Law text:** article text comes only from the official Journal Officiel (JORADP), is never generated, and a law pack is reviewed by a person before it is published (FR-LAW-04).
- **NVIDIA Brev:** contract text sent to Brev goes to an org-controlled GPU instance only (never a third-party model API). Request logging stays off on the instance, and the instance's disk is destroyed on `make brev-down`.

## 11. Key entities

| Entity (Beanie model) | Key fields |
|---|---|
| `ContractDocument` | file_name, file_id, content, clauses[], risks/findings, compliance_score, category, status, version, org_id, created_by |
| `ProcessingJob` | job_type (`extract_clauses` / `compliance_check`), contract_id, status, progress, stage_message, result, error |
| `Template` (policy) | name, clauses[{clause_id, title, text, limit?, mandatory}], country, policy_type, status, version, created_by |
| `Organization` · `Membership` · `Invite` | role ∈ {admin, editor, viewer}; the org stores its segment (FR-ONB-01) |
| `ContractFacts` | contract_id, category, facts[{key, value, unit?, clause_id \| absent}] (FR-LAW-13) |
| Law graph (Neo4j, not Beanie) | `Jurisdiction`, `Law`, `Article` (FR/AR text, `nature`, numeric limits), `Topic`, org-scoped `Finding`, with `REFERS_TO`, `AMENDED_BY`, `REPEALED_BY`, `COVERS`, `CITES` |
| Law finding (on the contract) | verdict, article_id, quote, explanation, fix, law-pack version (FR-LAW-14, FR-DEP-04) |
| `LawDomain` · `RoutingPlan` · `DomainResult` · `CrossDomainRisk` · `ContractFamily` (later) | domain registry entry (FR-FIELD-01); clause → domains with confidence and reason (FR-FIELD-02); per-domain status, findings and coverage (FR-FIELD-05/06); cross-domain risk with its citations (FR-FIELD-07); dossier (FR-FIELD-08) |
| `ContractVersion` | contract_id, version, content_hash, author, diff summary; a clause snapshot (`clause_id`, heading, normalized text hash, text) and an analysis snapshot (findings, score, law and policy results) (FR-REV-02) |
| `FindingDecision` · `OwnerRequirement` · `ReviewRound` | owner decision on a finding fingerprint with justification and author (FR-REV-05); requirement for the next version with target, expected outcome and optional numeric bound (FR-REV-06); version pair, reconciliation statuses, requirement results and unrequested changes (FR-REV-03/04/06/07) |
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
| Clause extraction finds zero clauses | Extraction stage → `failed` with a clear error. Business status does NOT advance. | Retry, or check the source document is actually parseable. |
| No official source found for policy discovery (FR-POL-06) | The dialog says "no official source found" for that jurisdiction. No candidate from a non-official host is shown. | Add the official host to the jurisdiction's allowlist, or write the policy by hand. |
| A citation was not in the agent's context, or an excerpt is not verbatim (FR-COMP-08, FR-POL-07, FR-LAW-06) | The citation or clause is dropped and counted. A finding left with no valid citation is shown as `unsourced`, never as a violation. | Review the dropped count on the result, then rerun the check. |
| A contract jurisdiction is not covered by any selected policy (FR-COMP-09) | The result names the coverage gap, and the recommendation is never `approve`. | Select or add a policy for that jurisdiction, then rerun. |
| Requirement check agent failed (FR-REV-06) | Requirements are shown as `not_checked`, never `met`. The rest of the round report is still shown. | Retry the requirement check. |
| Previous version has no snapshot (created before FR-REV-02) | The round report says "no previous analysis to compare", and every finding is `new`. | None needed; the next round reconciles normally. |

## 13. Roadmap & milestones

Order matters. Derham's value is *trustworthy* review, so the AI has to stop lying before anything else is built on top of it. Which issue implements what, and whether it's done, lives in GitHub issues.

| Milestone | Scope | Why this order |
|---|---|---|
| **M1 Truthful AI** (P0) | FR-AI-02..06, FR-AI-09, FR-AI-11, FR-AI-12, FR-COMP-02, FR-COMP-05, FR-EXT-05, NFR-01, NFR-11 | Every other feature shows AI output, so it must never be silently wrong. |
| **M2 Treatment lifecycle & tenancy** (P0) | FR-PIPE-06..10, FR-COMP-03, NFR-02 | Cross-org access and AI auto-approval are critical. The detail page and dashboard need one truthful state. |
| **M3 Real AI assistance** (P1) | FR-AI-07, FR-AI-08, FR-AI-10, FR-COMP-06 | Assistant surfaces must be real and grounded, and legal text must never change without confirmation. The Copilot's grounding is reused by the AI Chat. |
| **M4 Detail page & settings** (P1) | FR-UI-*, FR-SET-03..04 | Polish on top of truthful data. |
| **M5 Audit trail** (P2) | FR-AUD-* | Builds on the activity hash chain (FR-COL-04). |
| **M6 Integrations** (P3) | FR-INT-* | Webhooks first, since they unblock every CRM through Zapier or Make. |
| **M7 Billing** (P3) | FR-BILL-* | Only once there is something worth paying for. Needs M1–M4. |
| **M8 Algerian law compliance** (P0 for the competition) | FR-LAW-01..10, FR-LAW-13..16, FR-FIELD-*, FR-DEP-*, NFR-12 | Cited, versioned law is what makes findings credible for Algerian contracts. Builds on M1 (truthful AI). Scheduled ahead of M5–M7. Delivered domain by domain: **labour law first, in depth**, then commercial law, then the third domain (Q-6). |
| **M9 Expansion & go-to-market** | FR-LAW-11, FR-LAW-12, FR-DRAFT-*, FR-PROC-*, FR-ONB-*, FR-PLAN-01, FR-BILL-04, FR-LAND-01, FR-PWA-* | Turns the law engine into products for each segment. Competition priority inside M9: FR-LAW-11 (law chat), FR-ONB-01, FR-LAND-01, FR-PWA-01 and FR-PWA-03. |

## 14. Success metrics

These are measured after launch; they are not release gates.

| ID | Metric | Target |
|---|---|---|
| SC-01 | Median time from upload to treated contract (30 clauses, 14B model on the reference machine) | < 5 min |
| SC-02 | Share of findings citing a policy the user selected, measured through FR-COMP-08 | ≥ 90 % |
| SC-03 | Silent AI failures (failures shown as success, empty or compliant) | 0 |
| SC-04 | Share of reviews finishing with a recorded reviewer decision | ≥ 70 % |
| SC-05 | Lost edits reported | 0 |
| SC-06 | Share of stored discovered policy clauses whose excerpt verifies verbatim against the fetched source (FR-POL-07) | 100 % |

## 15. Open questions

| ID | Question | Owner | Status |
|---|---|---|---|
| Q-1 | Which hosted provider do we support first behind `LLM_PROVIDER`: Groq (already in config) or an OpenAI-compatible endpoint in general? | Team | Open |
| Q-2 | Copilot panel and AI Chat: wire them to the backend suggestions agent, or hide them until then? | Team | Resolved 2026-09-27: **option B**, make both real. The Copilot shows real findings and backend rewrites (FR-AI-08); AI Chat becomes a contract- and policy-grounded assistant with verified citations (FR-AI-10). |
| Q-3 | Rule engine: wire it in as a deterministic pre-check that complements the LLM, or delete it? | Team | Resolved 2026-12-18: wired in as the deterministic law-rules layer (FR-LAW-07, evaluated from `ContractFacts` by FR-LAW-13). |
| Q-4 | Delete the vendored `backend/blockchain/fabric-samples` and the dead services (`services/{classifier,compliance_with_prompt,consistency_checker}.py`, `repositories/{risk_repo,templates_repo}.py`, `api/risk.py`, empty `api/analytics.py`)? | Team | Open. `services/fabric.py` resolved 2026-09-27 (#48): deleted, no real anchoring built (FR-AUD-05 stays optional/future); the hash chain's internal-only guarantee is now shown in the `/activity/verify` response and the Activity tab, not just a code comment. |
| Q-5 | Who signs off a law pack before it is published (partner lawyer, law-faculty reviewer)? | Team | Open |
| Q-6 | Which third law domain? Proposed: personal data protection (Loi 18-07), small and cross-cutting, present in both labour and commercial contracts. Alternatives: public procurement, banking / Islamic finance. | Team | Open |
| Q-7 | One coordinator job with per-domain sub-stages, or one JetStream job per domain? | Team | Open |

## 16. Changelog

| Date | Version | Change |
|---|---|---|
| 2026-12-28 | 4.8 | Added FR-INT-05: vault API, so another application can deposit finished PDFs with an API key and read them back. |
| 2026-12-18 | 4.7 | Dropped FR-LAW-19 (lawyer directory and the law assistant's lawyer suggestions). |
| 2026-12-18 | 4.6 | One assistant: the law assistant and the contract chat are merged (FR-LAW-17 reworded, FR-LAW-19 follows). Two chats on the same engine made people pick one for no benefit, and a contract question often turns into a law question. |
| 2026-12-18 | 4.5 | Law assistant and lawyers. New FR-LAW-17 ("Ask the law": a law-only assistant separate from the contract chat), FR-LAW-18 (open the real Journal Officiel page of a citation, quote highlighted) and FR-LAW-19 (self-listed lawyer directory, suggested by the law assistant per law domain). |
| 2026-12-18 | 4.4 | Review rounds. New goal G-9 and glossary terms *Owner* and *Review round*. New §8.21 FR-REV-01..08: new version uploaded into the same contract, per-version clause and analysis snapshots, deterministic finding reconciliation across versions (`carried/resolved/persisting/regression/new/needs_review`, clauses matched by text similarity), unrequested changes, owner decisions on findings (never sent to the agent, never hiding its verdict), owner requirements checked with code-verified quotes, round report, approval per version. FR-COL-06 now decides once per version; FR-COMP-06 keeps the previous analysis on a new version. `ContractVersion` snapshots and new entities, two failure states. |
| 2026-12-18 | 4.3 | Law findings in Arabic: FR-LAW-14 now requires every law finding's verdict, explanation, article quote (from the official Arabic text) and proposed wording in Arabic as well; NFR-09 notes the exception to the English-only UI (#10). |
| 2026-12-18 | 4.2 | Law domain specialization. §1 step 3b and new goal G-8. New §8.20 FR-FIELD-01..08: domain registry, per-clause routing with a stored routing plan, a coded coordinator, per-domain scope, per-domain status, aggregation after citation checks (one result per domain, no averaged legal score), cross-domain risks, dossiers (later). FR-LAW-02 and FR-LAW-05 now retrieve per law domain, not per document category. NFR-05 (per-provider domain concurrency), NFR-06 (2-domain budget), category vs. domain constraint, entities, M8 delivered domain by domain, new Q-6 and Q-7. |
| 2026-12-18 | 4.1 | Document trust. New FR-POL-06 (official-host allowlist per jurisdiction, HTML and PDF, passage selection, explicit "no official source found") and FR-POL-07 (verbatim source excerpt verified in code). New FR-COMP-08 (policy citation check, `unsourced` findings) and FR-COMP-09 (contract jurisdictions; a coverage gap blocks `approve`). FR-LAW-09 reworded: a foreign governing law gives partial coverage. New FR-LAW-16 (overriding Algerian articles still checked under a foreign governing law; numbered 16 because FR-LAW-11 is the law chat). Three new failure states, SC-02 measured through FR-COMP-08, new SC-06. |
| 2026-12-18 | 4.0 | Algerian law compliance and product expansion. §1 step 3b, §2 pointer to `docs/BUSINESS.md`, goal G-7. N-3 reworded (law findings are decision support for a lawyer), N-5 (DZD-only billing), N-6 (installable PWA allowed), new N-7 (no fabricated social proof). New FR-LAW-09..15: not-covered reporting, evaluation harness, law chat tools, law change alerts, `ContractFacts`, legal-reasoning agent with verdicts, mandatory-elements checklist. FR-LAW-01..08 were already defined, so the earlier law-library and retrieval drafts are not repeated, and FR-LAW-13..15 replace the drafts' clashing numbers 03, 05 and 07. New §8.15 FR-DEP (on-prem), §8.16 FR-DRAFT, §8.17 FR-PROC, §8.18 FR-ONB/FR-PLAN/FR-LAND, §8.19 FR-PWA; FR-BILL-01 made gateway-neutral, new FR-BILL-04 (DZD gateway). New NFR-12 (data residency), law-text constraint, entities, milestones M8 (renamed, P0) and M9, Q-3 resolved, new Q-5. |
| 2026-12-18 | 3.9 | New §8.14 Legal engine & law library (FR-LAW-01..08): multilingual hybrid retrieval (`bge-m3` + reranker), Neo4j law graph (new runtime dependency, approved by the team), built-in Algerian law library from official sources, citation validation, deterministic numeric law rules (resolves FR-COMP-07). FR-LAW-01 supersedes FR-POL-02's embedding model. New milestone M8. |
| 2026-12-18 | 3.8 | AI Chat moved off Hermes Agent into an in-backend tool loop: reworded FR-AI-10. Hermes's `identity_header` is a fixed value set at connect time, not copied from each request, so one shared Hermes could only call our tools as nobody or as one fixed user (a cross-tenant leak). Its default terminal/file/browser tools were a second risk. |
| 2026-09-27 | 3.6 | AI Chat rebuilt on Hermes Agent (self-hosted, MIT-licensed) behind a permission-enforcing MCP bridge, superseding #56's plan for a simpler self-built engine (#62, closes D-12: the old `AI_RESPONSES` scripted demo — fabricated sources and confidence scores — is gone). Reworded FR-AI-10 for the new architecture (real tool-use agent, MCP bridge with per-request identity tokens, SSE `/chat/stream`, stateless per-session — no cross-tenant memory). Live verification against a real running Hermes instance was **not** done as part of this change (no service was started); required before this ships to a demo — see the PR body. |
| 2026-09-27 | 3.5 | Policies page: the Discover/New Policy tabs are gone, replaced by one "Add policies" (+) dialog (#59). Reworded FR-POL-03 (discovery tab → dialog); new FR-POL-05 (grounded web discovery: search → fetch → LLM draft → verify, every candidate cites a fetched `source_url`, added via a bulk-create endpoint, always `draft`). |
| 2026-09-27 | 3.4 | NVIDIA Brev added as the primary LLM backend option (#63): amended FR-AI-02 (`brev` in `LLM_PROVIDER`) and FR-AI-05 (`/health/llm` reports primary/fallback/active); new FR-AI-11 (per-call reasoning, automatic Ollama fallback, never a silent empty result) and FR-AI-12 (Brev lifecycle commands, GPU profiles, idle guard, spend ledger); NFR-06 gained per-tier latency targets; new NFR-11 (Cost: $100 of credits covers a 4-day-to-1-week demo push, no profile above $3.30/hr or multi-GPU). Verified live against a real Brev instance before merge (issue #63 §8; evidence in PR #76). |
| 2026-09-27 | 3.3 | Product direction change: N-1 (no real-time co-editing) is superseded — user explicitly requested live collaborator cursors after seeing #81's conflict-resolution UI, and confirmed the full CRDT build (not a scoped-down cursor-only approximation) after a feasibility review flagged the real cost (editor replacement, new WebSocket/broadcast infra, largely retiring FR-COL-07's conflict path for live sessions). New FR-COL-08 (CRDT merge, replacing the plain-text editor), FR-COL-09 (live cursor/selection via CRDT awareness), FR-COL-10 (save checkpoints still produce a `ContractVersion`, FR-AUD-02). FR-COL-07 reworded: still covers the reconnect/offline-edit conflict case, no longer the common concurrent-editing case. |
| 2026-09-27 | 3.2 | Product direction change: N-2 (no e-signature capture) is superseded — new §8.13 `FR-SIGN` adds real signature capture on the `signed` transition (FR-SIGN-01) and paginated signed-PDF export (FR-SIGN-02). Also added FR-PIPE-11: zero-clause extraction results must fail loudly (`failed`, not `done`), not silently advance the contract as if it were treated — a real NFR-01 violation found in production. |
| 2026-09-27 | 3.1 | Q-4 partially resolved: `services/fabric.py` (unwired blockchain stub) deleted rather than wired up (#48). No real anchoring built — FR-AUD-05 stays optional/future work. The activity hash chain's internal-only guarantee is now user-visible (`/activity/verify` response, Activity tab), not just a code comment. |
| 2026-09-27 | 3.0 | The PRD is now requirements-only. Removed every status marker and Issue/PR column, the known-defects list and the issue ↔ requirement traceability. Progress is tracked only in GitHub issues, which cite requirement IDs. Finishing an issue no longer requires a PRD edit. Sections renumbered. |
| 2026-09-27 | 2.3 | Synced with shipped work: #27 closed. M1 shipped for the AI agents: `get_model(role)` factory (FR-AI-02), stub connector and `/agno` removed (FR-AI-03), typed LLM errors (FR-AI-04), `GET /health/llm` and UI gating (FR-AI-05), segmenter hardening (FR-AI-06), structured logging (FR-AI-09). FR-COMP-02 (D-1) and FR-COMP-05 (D-2) marked shipped. OCR remainder (FR-EXT-05, D-3) moved to new issue #53. NFR-01 stays partial until #53 lands. D-9 reworded: partial results can't auto-approve anymore, but the AI still approves on its own (#50). Q-2 resolved (option B: make both AI surfaces real): FR-AI-08 rewritten for the Copilot (#26), new FR-AI-10 for AI Chat (#56), new defect D-12 (fabricated sources and confidence), M3 renamed "Real AI assistance". |
| 2026-09-27 | 2.2 | Synced with the reorganized tracker: #25 → #50 (backend) and #51 (UI); #23 → #47/#48/#49; #19 and #28 closed. Critical issue bodies rewritten against this PRD. |
| 2026-09-27 | 2.1 | Added verified defects D-8 (tenancy holes), D-9 (AI auto-approval), D-10 (stale analysis after a content edit) and D-11 (compliance summary not persisted). Added FR-PIPE-09/10 and NFR-10 (backend tests required, no LLM tests, no frontend tests). Marked NFR-02 and FR-COMP-03 partial. Resolved Q-5. |
| 2026-09-27 | 2.0 | Restructured into an agent-ready PRD: stable requirement IDs, EARS acceptance criteria, status per requirement, traceability. Added verified defects D-1..D-7 and the roadmap M1–M7. Removed the claim that compliance currently uses the Qdrant policy library end to end (see D-1). |
| 2026-09 | 1.0 | First PRD: core pipeline plus the collaboration suite (#30–#36). |
