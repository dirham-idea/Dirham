---
name: implement-issue
description: Implement a GitHub issue of this repo end to end. Map it onto docs/PRD.md (the source of truth), create an issue branch, gather full context, load the relevant skills, research current docs if needed, implement in small verified steps with one-line conventional commits, update the PRD, then open a PR to main without waiting for CI. Use when asked to "implement issue N", "work on #N" or "/implement-issue N".
argument-hint: <issue-number>
disable-model-invocation: true
---

# implement-issue

**Input:** the issue number. It arrives as `$ARGUMENTS`, or in the user's message (for example `42` or `#42`). If you have no number, ask for one and stop.

Work through the phases **in order**. Don't skip the context or planning phases, even when the issue looks small.

## Phase 0: Preflight

```bash
gh auth status                        # must be logged in
git status --porcelain                # must be empty; if not, STOP and ask (never stash or discard someone's work)
git fetch origin && git switch main && git pull --ff-only
```

## Phase 1: Context (PRD first, issue second)

1. **Read `AGENTS.md`**, plus `backend/AGENTS.md` and/or `frontend/AGENTS.md` for the areas you'll touch.
2. **Read the issue in full:**
   ```bash
   gh issue view <N> --comments
   gh issue view <N> --json title,labels,body,state
   ```
   Also read any issues it references (`#nn`), and its parent epic or sub-issues.
3. **Map it to the PRD.** Open `docs/PRD.md` and find, using §17 Traceability:
   - the requirement rows (`FR-…`, `NFR-…`) this issue covers
   - their acceptance criteria
   - related defects (§13)
   - non-goals (§4)
   - open questions (§16)

   The **PRD wins**. If the issue asks for something the PRD excludes or contradicts, implement the PRD's version and record the conflict in the PR body. If a decision is unresolved and blocks you (an open `Q-*`), ask the user before building.
4. **Read the code** named in the issue and PRD rows before planning. Confirm each "current state" claim yourself; issues go stale. Note the existing patterns you'll reuse.
5. If the issue is **closed**, or has no actionable spec (e.g. a one-line title), report that and stop.

## Phase 2: Branch

The type comes from the labels: `bug` → `fix`, `enhancement` → `feat`, otherwise `chore`, `docs` or `refactor` as fits. The slug is 3–5 kebab-case words taken from the title.

```bash
git switch -c <type>/<N>-<slug>       # e.g. fix/27-truthful-ai-agents
```

## Phase 3: Skills & research

1. Load the skills from `.agents/skills/` that match the areas you're touching (list in `AGENTS.md` → "Skills available"). Typical mapping:

   | Area | Skills |
   |---|---|
   | FastAPI routes/services | `fastapi`, `uv-package-manager` |
   | Beanie/Mongo models or queries | `mongodb-schema-design`, `mongodb-query-optimizer` |
   | Qdrant or embeddings | `qdrant-clients-sdk` |
   | React/TanStack/Tailwind/shadcn | `vercel-react-best-practices`, `tanstack-query-best-practices`, `tanstack-router-best-practices`, `shadcn`, `tailwind-design-system`, `frontend-design` |
   | Tests | `python-testing-patterns`, `vitest`, `test-driven-development`, `webapp-testing` |
   | Docker/CI | `multi-stage-dockerfile`, `github-actions-templates` |
   | Always | `writing-plans`, `verification-before-completion`, `conventional-commit` |
   | Bugs | `systematic-debugging` |
   | Auth/payments/webhooks/secrets | `security-review` |

2. **Research when the issue involves an external API, SDK or library behavior** (Stripe, HubSpot, Salesforce, agno providers, Ollama, NVIDIA NIM …). Run web searches for the *current* official docs, and check the installed versions first (`backend/uv.lock`, `frontend/package.json`) so the code matches what's actually installed. Cite the sources in the PR body.

## Phase 4: Plan

Write a short numbered plan in which **each step is one small, independently verifiable change, and one commit**. Order it so the tree stays green after every step (backend model → service → API → frontend client → UI → tests → docs). Map each step to the PRD acceptance criteria it satisfies. Show the plan to the user, then continue unless they object.

## Phase 5: Implement, step by step

For each step:

1. Make the change, following the existing patterns and the `AGENTS.md` boundaries.
2. Verify it:
   - Run `make check-backend` and/or `make check-frontend`.
   - Run `make test` if there are tests.
   - Add or extend tests where the change is testable (mock the LLM; never call Ollama in tests).
3. Commit **one line**, conventional, with no body and no `Co-Authored-By` or other trailers:
   ```bash
   git add <files> && git commit -m "<type>(<scope>): <imperative subject> (#<N>)"
   ```
   Examples:
   - `fix(ai): fail compliance agent loudly instead of scoring 1.0 (#27)`
   - `feat(pipeline): add treatment-status endpoint (#25)`

Never commit `.env`, secrets or generated junk. If a check fails, fix it before moving on. Don't pile up broken steps.

## Phase 6: Update the PRD

In `docs/PRD.md`, for every requirement you completed:

- set its status (✅, or 🟡 if only partly done)
- add the PR or issue link
- update §13 if you fixed a defect
- add one line to the §18 Changelog

Commit it: `docs(prd): mark FR-… as shipped (#<N>)`.

## Phase 7: Pull request (don't wait for CI)

Run `make check` once more, then:

```bash
git push -u origin HEAD
gh pr create --base main --title "<type>(<scope>): <summary> (#<N>)" --body "$(cat <<'EOF'
Closes #<N>

## PRD
Implements: FR-…, FR-… (docs/PRD.md updated)

## Summary
- …

## Test plan
- [x] make check
- [ ] <manual steps a reviewer can follow>

## Notes
<PRD/issue conflicts, follow-ups, sources consulted>
EOF
)"
```

Report the PR URL and a 3–5 line summary to the user, then **stop**. Don't wait for, poll or re-run CI; don't merge; don't push to `main`.
