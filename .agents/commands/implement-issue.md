---
description: Implement a GitHub issue end to end (PRD-first), then open a PR to main without waiting for CI
argument-hint: <issue-number>
---

# /implement-issue

**Issue:** `$ARGUMENTS`. This is the issue number, e.g. `42` or `#42`. Agents that don't substitute `$ARGUMENTS` take it from the user's message instead. If you have no number, ask for one and stop.

Work through the phases **in order**. Don't skip the context or planning phases, even when the issue looks small.

## Phase 0: Preflight

```bash
gh auth status                        # must be logged in
git status --porcelain                # must be empty; if not, STOP and ask (never stash or discard someone's work)
git fetch origin && git switch main && git pull --ff-only
```

## Phase 1: Context (PRD first, issue second)

1. **Read `AGENTS.md`**, plus `backend/AGENTS.md` and/or `frontend/AGENTS.md` for the areas you'll touch. For **any UI change**, also read `frontend/DESIGN.md` and follow its recipes; if the issue touches a file listed in its §12 design debt, fix that debt in the same direction.
2. **Read the issue in full:**
   ```bash
   gh issue view <N> --comments
   gh issue view <N> --json title,labels,body,state
   ```
   Also read any issues it references (`#nn`), and its parent epic or sub-issues.
3. **Map it to the PRD.** The issue cites requirement IDs (`FR-…`, `NFR-…`). Open `docs/PRD.md` and read:
   - those requirements and their acceptance criteria
   - non-goals (§4)
   - constraints (§10)
   - open questions (§15)

   The PRD holds requirements only. Whether something is done is known only from GitHub issues and the code.

   The **PRD wins**. If the issue asks for something the PRD excludes or contradicts, implement the PRD's version and record the conflict in the PR body. If a decision is unresolved and blocks you (an open `Q-*`), ask the user before building.
4. **Read the code** named in the issue and PRD rows before planning. Confirm each "current state" claim yourself; issues go stale. Note the existing patterns you'll reuse.
5. If the issue is **closed**, or has no actionable spec (e.g. a one-line title), report that and stop.
6. **Check its blockers** (native GitHub "blocked by" links):
   ```bash
   gh api repos/{owner}/{repo}/issues/<N>/dependencies/blocked_by --jq '.[] | select(.state=="open") | "#\(.number) \(.title)"'
   ```
   If this prints anything, the issue isn't ready. Report the open blockers and stop, unless the user explicitly says to go ahead anyway. The dependency comment on the issue explains each link and what to coordinate with parallel issues.

## Phase 2: Branch

The type comes from the labels: `bug` → `fix`, `enhancement` → `feat`, otherwise `chore`, `docs` or `refactor` as fits. The slug is 3–5 kebab-case words taken from the title.

```bash
git switch -c <type>/<N>-<slug>       # e.g. fix/27-truthful-ai-agents
```

## Phase 3: Skills & research

1. Load the skills from `.agents/skills/` (`.claude/skills/` in Claude Code) that match the areas you're touching (list in `AGENTS.md` → "Skills available"). Typical mapping:

   | Area | Skills |
   |---|---|
   | FastAPI routes/services | `fastapi`, `uv-package-manager` |
   | Beanie/Mongo models or queries | `mongodb-schema-design`, `mongodb-query-optimizer` |
   | Qdrant or embeddings | `qdrant-clients-sdk` |
   | React/TanStack/Tailwind/shadcn | `vercel-react-best-practices`, `tanstack-query-best-practices`, `tanstack-router-best-practices`, `shadcn`, `tailwind-design-system`, `frontend-design` |
   | Tests (backend only) | `python-testing-patterns`, `test-driven-development` |
   | Docker/CI | `multi-stage-dockerfile`, `github-actions-templates` |
   | Always | `writing-plans`, `verification-before-completion`, `conventional-commit` |
   | Bugs | `systematic-debugging` |
   | Auth/payments/webhooks/secrets | `security-review` |

2. **Research when the issue involves an external API, SDK or library behavior** (Stripe, HubSpot, Salesforce, agno providers, Ollama, NVIDIA NIM …). Run web searches for the *current* official docs, and check the installed versions first (`backend/uv.lock`, `frontend/package.json`) so the code matches what's actually installed. Cite the sources in the PR body.

## Phase 4: Plan

Write a short numbered plan in which **each step is one small, independently verifiable change, and one commit**. Order it so the tree stays green after every step (backend model → service → API → frontend client → UI → docs; backend tests ship inside each backend step, not as a separate one at the end). Map each step to the PRD acceptance criteria it satisfies. Show the plan to the user, then continue unless they object.

## Phase 5: Implement, step by step

For each step:

1. Make the change, following the existing patterns and the `AGENTS.md` boundaries.
2. **Tests, backend only.** If the step touches `backend/`, it MUST come with unit and/or integration tests in the same commit:
   - **Unit** (`backend/tests/unit/`): pure logic such as parsers, sanitizers, scoring or roll-up math, state transitions and permission checks. No database.
   - **Integration** (`backend/tests/integration/`): endpoints and services against the real test MongoDB, through the `db`, `api` and `make_client` fixtures in `backend/tests/conftest.py`. Cover the happy path, authorization (403 for a non-member or wrong role, 404) and failure paths.
   - **Only where possible.** Never test anything that needs or depends on an LLM's output (agents, prompts, generated text, embeddings). You may test the deterministic code *around* an agent by stubbing it at its boundary: for example, that a raised agent error marks the job `failed` and never produces `score=1.0`.
   - **Never add frontend tests.** No vitest, Playwright or testing-library files under `frontend/`.
3. Verify it:
   - Run `make test` (backend unit and integration; it starts a disposable MongoDB).
   - Run `make check-backend` and/or `make check-frontend`.
   - All of it must pass before you commit.
4. Commit **one line**, conventional, with no body and no `Co-Authored-By` or other trailers:
   ```bash
   git add <files> && git commit -m "<type>(<scope>): <imperative subject> (#<N>)"
   ```
   Examples:
   - `fix(ai): fail compliance agent loudly instead of scoring 1.0 (#27)`
   - `feat(pipeline): add treatment-status endpoint (#50)`

Never commit `.env`, secrets or generated junk. If a check fails, fix it before moving on. Don't pile up broken steps.

## Phase 6: PRD (only if a requirement changed)

**Don't update the PRD just because you finished the issue.** It tracks no status. Edit `docs/PRD.md` only if the work changed a requirement itself (you added, reworded or dropped one, or a user-approved scope decision changed it). In that case, update the requirement text, add one line to the §16 Changelog, and commit it as `docs(prd): <what changed> (#<N>)`.

## Phase 7: Pull request (don't wait for CI)

Run `make check` and `make test` once more, then:

```bash
git push -u origin HEAD
gh pr create --base main --title "<type>(<scope>): <summary> (#<N>)" --body "$(cat <<'EOF'
Closes #<N>

## PRD
Implements: FR-…, FR-…

## Summary
- …

## Test plan
- [x] make check
- [x] make test (new tests: <list>)
- [ ] <manual steps a reviewer can follow>

## Notes
<PRD/issue conflicts, follow-ups, sources consulted>
EOF
)"
```

Report the PR URL and a 3–5 line summary to the user, then **stop**. Review, merging and cleanup happen through `/review-pr <PR>`. Don't wait for, poll or re-run CI; don't merge; don't push to `main`.
