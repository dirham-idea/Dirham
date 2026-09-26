# Derham

**Product Requirements Document**
Version 1.0 · Status: Core pipeline live, collaboration suite shipped · Tracking: Issue #19 and children

AI-assisted contract lifecycle management, with a real collaboration layer. Derham takes a contract from upload to signed decision: it reads the document, breaks it into clauses, checks those clauses against your policies, and — as of this revision — lets a team actually work the review together instead of emailing PDFs back and forth.

## Contents

- [Overview](#overview)
- Core platform
  - [Upload & processing pipeline](#upload--processing-pipeline)
  - [Text extraction & clause segmentation](#text-extraction--clause-segmentation)
  - [Compliance & risk checking](#compliance--risk-checking)
  - [Policy management](#policy-management)
  - [AI clause suggestions](#ai-clause-suggestions)
  - [Auth & onboarding](#auth--onboarding)
- Collaboration suite (#19)
  - [#30 Organization roles — foundation](#30-organization-roles--foundation)
  - [#31 Team management](#31-team-management)
  - [#32 Clause-anchored comments](#32-clause-anchored-comments)
  - [#33 Activity feed](#33-activity-feed)
  - [#34 Notifications & @mentions](#34-notifications--mentions)
  - [#35 Approval workflow](#35-approval-workflow)
  - [#36 Concurrent editing safety](#36-concurrent-editing-safety)
- [Technical stack](#technical-stack)
- [Known gaps](#known-gaps)

---

## Overview

Derham is built for teams who negotiate and review contracts under time pressure — legal, procurement, and finance reviewers who need to know what a contract says and whether it's safe to sign, without reading every clause by hand.

- **Understand instantly** — Upload a PDF, scan, or draft. Derham extracts the text, segments it into numbered clauses, and classifies the contract type automatically.
- **Catch what's risky** — Every clause is checked against your organization's own policy library, producing scored findings instead of a vague "looks fine."
- **Review as a team** — Comments, @mentions, reviewer sign-off, and an audit trail replace the email thread a contract review usually turns into.
- **Never lose a change** — Two people can't silently overwrite each other's edits — Derham detects the conflict and shows who else has the document open.

---

## Core platform

What already exists before a contract is ever shared with a reviewer — the pipeline that turns a raw upload into something a person or a policy engine can reason about.

### Upload & processing pipeline
**Status: Shipped**

A contract enters Derham as a file (PDF, DOCX, or an image — JPG, PNG, WEBP, HEIC, TIFF) or as pasted text for a hand-drafted agreement. The file is stored in object storage and the contract record is created immediately in **Draft** status; extraction and compliance checking happen afterward as background jobs, so the upload itself never blocks on the slow part.

- Clause extraction and compliance checking run as durable jobs over a message queue, not inline — the UI polls or streams progress rather than holding the request open.
- A crashed job lands the contract in **Processing Failed** (distinct from a human **Rejected** decision) with a one-click retry.

```
POST /contract/upload-contract → job_id via /contract/{id}/extract-clauses, /compliance-check
```

### Text extraction & clause segmentation
**Status: Shipped**

DOCX files are parsed directly; PDFs attempt fast digital text extraction first and fall back to OCR only when the page has no usable text layer (a scan, a photo of a signed page). An LLM agent then segments the raw text into a hierarchical clause list — id, heading, level, text — handling both left-to-right and Arabic/RTL numbering schemes, and classifies the whole document into one of seven contract types (Credit Facility, Security, Islamic Finance, Real Estate, Employment, Commercial, Procurement).

OCR fallback: NVIDIA NIM `nemoretriever-ocr` · Segmentation: local Ollama agent via Agno

### Compliance & risk checking
**Status: Shipped**

Two specialist AI agents — one for general compliance, one for tariff/financial risk — read the extracted clauses against your organization's own policy library and produce structured findings: type, severity, confidence, which clause it applies to, which policy it cites, and a suggested remediation. Derham rolls this up into an overall compliance score, a count of findings by severity, a list of any critical clauses the contract is missing entirely, and a plain-language recommendation: approve, or send for review.

Sequential agent execution (one at a time, 150s cap each) against a Qdrant-indexed policy library — deliberately throttled since both agents share one local LLM.

### Policy management
**Status: Shipped**

A policy in Derham is a reusable, versioned template of named clauses — each optionally carrying a numeric limit (a liability cap, a notice period) and a mandatory flag — scoped to a country and a policy type. Policies move through draft → active → archived, and every save re-indexes the policy's content so the compliance agents can retrieve it as a live reference the next time a contract is checked.

### AI clause suggestions
**Status: Shipped**

While editing a contract's text, Derham suggests 3–5 concrete edits — add a clause, strengthen a term, clarify ambiguous language — tagged and scored for relevance, streamed back as the model generates them. This is a real, backend-connected feature distinct from the two mocked ones flagged in [Known gaps](#known-gaps).

### Auth & onboarding
**Status: Shipped**

Standard email/password auth over httpOnly JWT cookies. A workspace (organization) isn't something you set up in a wizard — it's created automatically the first time you upload a contract, so a new account never sits in a dead-end "create your org" screen. Anyone invited before they registered is attached to the org automatically the moment they sign up.

---

## Collaboration suite

The reason this revision exists: a contract review was previously a single person's job. These seven pieces (tracked under issue #19) turn it into something a team can actually run together — with a record of who did what, and no step where someone's work silently vanishes.

### #30 Organization roles — foundation
**Status: Shipped**

The permission model everything else in this suite is built on. Every user belongs to an organization with one of three roles — **Admin**, **Editor**, **Viewer** — ranked so an Admin check also passes for anyone who needs "Editor or higher," rather than every endpoint hand-rolling its own comparison.

### #31 Team management
**Status: Shipped**

Admins invite teammates by email in bulk. Someone who already has an account is added immediately; someone who doesn't yet becomes a pending invite that resolves into real membership the moment they register. Admins can change a member's role or remove them outright — with one guardrail: an org can never be left with zero Admins, so the last one can't demote or remove themselves into a dead end.

### #32 Clause-anchored comments
**Status: Shipped**

Threaded discussion directly on a contract — optionally pinned to a specific clause, or left as a general note on the document. Any org member can comment or resolve a thread; only the original author can delete their own comment. Every comment writes an entry to the activity feed below, so a reviewer catching up doesn't have to open the Comments tab just to know something was said.

### #33 Activity feed
**Status: Shipped**

A per-contract timeline of everything that happened to it — created, edited, status changed, commented on, sent for review, decided. What makes it more than a log table: every entry stores the hash of the entry before it, so the whole history forms a chain. Editing or deleting a row directly in the database — bypassing the app entirely — breaks that chain at exactly the point it was tampered with, and an admin-only verify endpoint proves whether the record is still intact.

```
SHA-256(prev_hash + entry fields) per row
GET /activity/verify → first broken entry, or a clean bill of health
```

### #34 Notifications & @mentions
**Status: Shipped**

Replaces a prior notification system that was entirely disconnected — it imported code that didn't exist and was never wired into the app. The rebuilt version is a real in-app inbox: typing `@name` in a comment notifies that teammate if they actually have access to the contract, and the same mechanism fires on a status change, a role change, a reviewer assignment, and a review decision — not mentions alone. Each person's notification preferences are real, stored settings that are checked *before* a notification is created, not a cosmetic checkbox that does nothing.

### #35 Approval workflow
**Status: Shipped**

A human review decision, layered on top of — not replacing — the AI compliance status. An editor assigns a specific reviewer; that reviewer approves or requests changes, optionally with a note, and the decision is visible to everyone on the contract. Only the assigned reviewer can decide, and only once — a second attempt, or a decision from anyone else, is rejected outright.

### #36 Concurrent editing safety
**Status: Shipped**

Two people editing the same contract used to silently overwrite each other — whoever saved last simply won. Every contract now carries a version number that a save must match; if someone else saved in between, the write is rejected with a clear conflict instead of clobbering their change, and the editor is prompted to reload before continuing. Separately, while a contract's edit view is open, a lightweight presence signal shows anyone else who has that same tab open right now — so the conflict is visible before it happens, not just recoverable after.

Full real-time co-editing (character-by-character merging) was deliberately left out of scope — this prevents data loss and shows who's around, without the infrastructure a live merge engine would require.

---

## Technical stack

Local-first by design — the AI pipeline runs against a self-hosted model rather than a metered external API.

| Layer | Choice |
|---|---|
| Backend | FastAPI, `Beanie` ODM over MongoDB |
| Frontend | React, TanStack Router / Query |
| LLM generation | Local `Ollama` (qwen3:14b) via the Agno agent framework |
| Embeddings | `nomic-embed-text`, indexed in Qdrant |
| OCR | NVIDIA NIM hosted `nemoretriever-ocr` |
| Object storage | MinIO |
| Background jobs | NATS JetStream |
| Live updates | Server-sent events (job progress, edit presence) |

---

## Known gaps

This PRD is written to be accurate, not to flatter the product. Three things worth knowing before you build on top of them.

> **Mocked** — the Copilot Assistant panel and the standalone AI Chat page are **not** connected to any backend model. Both simulate a response with keyword heuristics and a fake delay. Only the clause-suggestions feature is real AI.

> **Stub** — the Analytics API exists as a route file with everything commented out. There is no analytics feature to speak of yet.

> **Unwired** — a deterministic rule engine (regex checks for unlimited-liability language, one-sided termination, missing indemnity) exists in the codebase but isn't called anywhere in the live compliance-check flow.

---

*Derham — Contract Lifecycle Management · Collaboration suite: #30–#36, tracked under #19*
