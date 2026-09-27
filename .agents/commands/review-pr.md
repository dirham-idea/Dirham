---
description: Review a PR against its linked issue and the PRD; if it does the job and CI is green, merge it and clean up (issue, branches)
argument-hint: <pr-number>
---

# /review-pr

**PR:** `$ARGUMENTS`. This is the PR number, e.g. `57` or `#57`. Agents that don't substitute `$ARGUMENTS` take it from the user's message instead. If you have no number, ask for one and stop.

**Goal:** decide whether this PR **does the job its issue asked for** and is safe to merge. If it is, merge it and clean up everything. If it isn't, leave precise, actionable feedback and stop.

Be **pragmatic, not pedantic.**
- A PR that delivers the issue's intent and its critical acceptance criteria, has no blockers, and passes CI gets merged.
- Nice-to-haves, polish, and small follow-ups don't block a merge. Record them in the review comment instead.

Work through the phases **in order**. Never merge with failing CI, unresolved conflicts, or a blocker from Phase 4.

## Phase 0: Preflight

```bash
gh auth status
git status --porcelain            # must be empty; if not, STOP and ask (never stash or discard someone's work)
git fetch origin --prune
```

## Phase 1: Full context (the PR, then the issue, then the PRD)

1. **The PR:**
   ```bash
   gh pr view <N> --json number,title,body,state,isDraft,author,baseRefName,headRefName,headRefOid,mergeable,mergeStateStatus,closingIssuesReferences,commits,files,reviewDecision
   gh pr diff <N>
   gh pr view <N> --comments
   ```
   Stop and report if the PR is closed, is a draft, or doesn't target `main`.
2. **The linked issue(s):** from `closingIssuesReferences`, or from `Closes #n` in the body.
   ```bash
   gh issue view <n> --comments
   ```
   Collect its **acceptance criteria**, "What to do" list, required tests and out-of-scope items. If no issue is linked, review against the PR's own description and say so.
3. **The PRD:** read the `docs/PRD.md` requirements that the issue or PR cites (`FR-…`, `NFR-…`), the non-goals (§4), and the constraints. The PRD wins over the issue if they disagree.
4. **Repo rules:** read `AGENTS.md`, plus `backend/AGENTS.md` and/or `frontend/AGENTS.md` for the touched areas. For **any UI change**, also read `frontend/DESIGN.md`.

## Phase 2: Skills & research

Load the skills from `.agents/skills/` (`.claude/skills/` in Claude Code) that match what the PR touches:

- **Always:** `verification-before-completion`, `security-review`
- **Backend:** `fastapi`, `python-testing-patterns`, `mongodb-schema-design`
- **Frontend:** `vercel-react-best-practices`, `tanstack-query-best-practices`, `shadcn`, `web-design-guidelines`
- **Other:** `qdrant-clients-sdk` for embeddings or retrieval, `github-actions-templates` for CI

If the PR relies on an external API, SDK or library behavior (Stripe, HubSpot, agno providers, Ollama, NVIDIA NIM…), run **web searches for the current official docs** and check the installed versions (`backend/uv.lock`, `frontend/package.json`) to confirm the usage is right.

## Phase 3: Verify locally

```bash
gh pr checkout <N>
make check        # backend lint + import smoke test, frontend typecheck + build, compose config
make test         # backend unit + integration tests (disposable MongoDB, no LLM)
```

If the change is runnable, exercise the main flow once (`make up`, then the API at `:8000/docs` or the UI at `:3001`). Use throwaway test data and delete it afterwards.

## Phase 4: Review

Build this checklist, citing evidence as `file:line` for each item:

| Area | Question |
|---|---|
| **Acceptance criteria** | Mark each issue criterion ✅ met · 🟡 partial · ❌ missing. |
| **Scope** | Does it do what the issue asked, without building non-goals or unrelated rewrites? |
| **Tests** | Backend changes ship unit and/or integration tests where the code is deterministic. Nothing tests LLM output, and there are no frontend tests (AGENTS.md). |
| **Boundaries** | No secrets or `.env` committed. No fake AI or silent failures (NFR-01). Every query scoped by `org_id` with roles enforced on the server. Long AI work runs as a job. Business status is kept separate from pipeline state. |
| **Security** | Access control, injection, and data exposure (use the `security-review` skill). |
| **UI** | Follows `frontend/DESIGN.md`: tokens, Phosphor icons, and loading, empty, error and disabled states. No dead buttons. |
| **Hygiene** | One-line conventional commits, no stray files, lockfiles consistent, the PRD updated if requirement text changed. |

**Blockers** (any one means do not merge):
- CI failing
- `make check` or `make test` failing
- merge conflicts
- a critical acceptance criterion missing
- a security or tenancy hole
- an NFR-01 violation (a failure shown as success)
- secrets committed
- a broken existing feature

**Not blockers:** minor 🟡 criteria, polish, refactors you'd do differently, or missing extras. List them as follow-ups.

## Phase 5: CI

```bash
gh pr checks <N> --watch --fail-fast
```

Every required check must pass. If one fails, read the log with `gh run view <run-id> --log-failed`. It's a blocker unless it's clearly an infrastructure flake, in which case re-run it once with `gh run rerun <run-id> --failed`.

## Phase 6: Decide

### A. Not ready (any blocker)

Post a review that lists each blocker (with `file:line` and the expected fix), then the non-blocking follow-ups. Don't merge. Report to the user and stop.

```bash
gh pr review <N> --request-changes --body "<review>"   # use `gh pr comment <N> --body …` if it's your own PR
```

### B. Ready: merge and clean up everything

1. **Record the review:** post a summary with the acceptance-criteria table, the checks run, and the follow-ups.
   ```bash
   gh pr review <N> --approve --body "<review>"   # or `gh pr comment` on your own PR
   ```
2. **Merge exactly the reviewed commit** with a merge commit, which keeps the PR's one-line conventional commits. This also deletes the branch locally and remotely.
   ```bash
   gh pr merge <N> --merge --delete-branch --match-head-commit <headRefOid>
   ```
3. **Close the linked issue(s)** if merging didn't close them automatically.
   ```bash
   gh issue view <n> --json state --jq .state
   gh issue close <n> --comment "Implemented in #<N>."
   ```
4. **Remove every leftover:**
   ```bash
   git switch main && git pull --ff-only
   git push origin --delete <headRefName> 2>/dev/null || true   # if the remote branch still exists
   git branch -D <headRefName> 2>/dev/null || true              # if the local branch still exists
   git worktree prune
   git fetch origin --prune
   ```
   Confirm with `git ls-remote --heads origin <headRefName>`, which should print nothing, and `gh pr view <N> --json state` → `MERGED`.

## Phase 7: Report

Give the user a short summary:

- **The verdict:** merged, or changes requested.
- **The acceptance-criteria table.**
- **What was verified:** `make check`, `make test`, CI, and any manual run.
- **The follow-ups.**
- **For a merge:** the merge commit, the issues closed, and the branches deleted.

Never force-merge, never use `--admin` to bypass checks, and never push fixes to someone else's PR branch unless the user asks.
