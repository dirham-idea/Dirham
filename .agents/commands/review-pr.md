---
description: Review a PR against its linked issue and the PRD, fix small gaps on its branch, wait for CI, then merge it and clean up (issue, branches)
argument-hint: <pr-number>
---

# /review-pr

**PR:** `$ARGUMENTS`. This is the PR number, e.g. `57` or `#57`. Agents that don't substitute `$ARGUMENTS` take it from the user's message instead. If you have no number, ask for one and stop.

**Flow:** review, then fix small gaps (pushed to the PR branch), then wait for CI (quietly), then merge, then clean up. One run and no extra prompt. It stops early only when the PR isn't ready or CI fails for a reason you can't fix.

**Goal:** make sure the PR **does the job its issue asked for** and is safe to merge. Be **pragmatic, not pedantic.**
- A PR that delivers the issue's intent and its critical acceptance criteria, with no blockers left, is ready.
- If something small is missing or wrong, **fix it yourself** instead of bouncing it back.
- Only large gaps go back to the author as requested changes.
- Nice-to-haves and polish never block. Record them as follow-ups.

---

Work through the phases **in order**.

## Phase 0: Preflight

```bash
gh auth status
git status --porcelain            # must be empty; if not, STOP and ask (never stash or discard someone's work)
git fetch origin --prune
```

## Phase 1: Full context (the PR, then the issue, then the PRD)

1. **The PR:**
   ```bash
   gh pr view <N> --json number,title,body,state,isDraft,author,baseRefName,headRefName,headRefOid,headRepository,headRepositoryOwner,isCrossRepository,maintainerCanModify,mergeable,mergeStateStatus,closingIssuesReferences,commits,files,reviewDecision
   gh pr diff <N>
   gh pr view <N> --comments
   ```
   Stop and report if the PR is closed, is a draft, or doesn't target `main`.
2. **The linked issue(s):** from `closingIssuesReferences`, or from `Closes #n` in the body.
   ```bash
   gh issue view <n> --comments
   ```
   Collect its **acceptance criteria**, "What to do" list, required tests and out-of-scope items. If no issue is linked, review against the PR's own description and say so.
3. **The PRD:** read the `docs/PRD.md` requirements that the issue or PR cites (`FR-…`, `NFR-…`), the non-goals (§4), and the constraints (§10). The PRD wins over the issue if they disagree.
4. **Repo rules:** read `AGENTS.md`, plus `backend/AGENTS.md` and/or `frontend/AGENTS.md` for the touched areas. For **any UI change**, also read `frontend/DESIGN.md`.

## Phase 2: Skills & research

Load the skills from `.agents/skills/` (`.claude/skills/` in Claude Code) that match what the PR touches:

- **Always:** `verification-before-completion`, `security-review`, `conventional-commit`
- **Backend:** `fastapi`, `python-testing-patterns`, `mongodb-schema-design`
- **Frontend:** `vercel-react-best-practices`, `tanstack-query-best-practices`, `shadcn`, `web-design-guidelines`
- **Other:** `qdrant-clients-sdk` for embeddings or retrieval, `github-actions-templates` for CI

If the PR relies on an external API, SDK or library behavior (Stripe, HubSpot, agno providers, Ollama, NVIDIA NIM…), run **web searches for the current official docs** and check the installed versions (`backend/uv.lock`, `frontend/package.json`) to confirm the usage is right.

## Phase 3: Verify locally

```bash
gh pr checkout <N>   # checks out the PR branch and sets its upstream, so `git push` goes to the PR
make check           # backend lint + import smoke test, frontend typecheck + build, compose config
make test            # backend unit + integration tests (disposable MongoDB, no LLM)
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

Then sort every gap into one of three buckets:

| Bucket | What counts | What you do |
|---|---|---|
| **Small: fix it** | Within the issue's scope, a clear fix, a handful of files, no design decision needed. For example: a missing backend test, a missed `org_id` filter, an error swallowed instead of raised, a missing loading, empty or error state, a dead button that needs disabling with a tooltip, a lucide icon instead of Phosphor, a lint or type error, a failing test, a small missed acceptance criterion, a stray file. | Phase 5 |
| **Large: send back** | Needs a rework, a design or product decision, a new dependency, a schema migration, or is most of the issue still undone. Also anything the `AGENTS.md` "Ask first" list covers. | Phase 6A |
| **Follow-up** | Polish, nice-to-haves, refactors you'd do differently, minor 🟡 criteria. | Listed in the review, not fixed |

**Blockers** (any one left unfixed means not ready): `make check` or `make test` failing · merge conflicts · a critical acceptance criterion missing · a security or tenancy hole · an NFR-01 violation (a failure shown as success) · secrets committed · a broken existing feature. A blocker that's small goes in the "fix it" bucket.

## Phase 5: Fix the small gaps (on the PR branch)

Skip this phase if there's nothing in the "fix it" bucket.

1. **Can you push?** If `isCrossRepository` is true and `maintainerCanModify` is false, you can't push to the PR. Move the fixes into the review as "suggested changes" (Phase 6A) instead.
2. **Conflicts with `main`:** if the PR conflicts, merge `main` into the branch (`git merge origin/main`), resolve, and commit as `chore: merge main into <branch>`. Never rebase or force-push a shared branch.
3. **One logical fix per commit**, each a one-line [Conventional Commit](https://www.conventionalcommits.org/) that references the issue. No body and **no `Co-Authored-By` trailer**. For example:
   ```bash
   git commit -m "test(backend): cover cross-org access on contract export (#50)"
   git commit -m "fix(frontend): disable unfinished 2FA button with a tooltip (#24)"
   ```
   Backend fixes ship with their tests, same as `/implement-issue`. Match the PR's code style.
4. **Re-verify before pushing:** `make check` and `make test` must pass.
5. **Push to the PR branch**, a plain push and never `--force`:
   ```bash
   git push
   git rev-parse HEAD      # the new head: this is the commit you reviewed
   ```

## Phase 6: Post the review

End every review with a marker line: `Reviewed head: <full-sha>`. The sha is `git rev-parse HEAD` after Phase 5, or `headRefOid` if you pushed nothing.

### A. Not ready (a large gap, or fixes you couldn't push)

List each blocker with its `file:line` and the expected fix, then the commits you did push (if any), then the follow-ups. Report to the user and **stop**. Don't merge.

```bash
gh pr review <N> --request-changes --body "<review>"   # on your own PR: gh pr comment <N> --body "<review>"
```

### B. Ready

Post the acceptance-criteria table, the checks you ran locally, the commits you pushed (short sha + subject), and the follow-ups. Then continue to Phase 7.

```bash
gh pr review <N> --approve --body "<review>"           # on your own PR: gh pr comment <N> --body "<review>"
```

## Phase 7: Wait for CI (token-cheap)

Waiting must cost almost nothing. **One silent, blocking command.** Never stream `--watch` output, never poll in a loop of separate tool calls, never dump whole logs.

```bash
sleep 20   # give GitHub time to register the checks for the new head
gh pr checks <N> --watch --fail-fast --interval 60 >/dev/null 2>&1; echo "ci-exit=$?"
```

- Run it with the longest tool timeout you have, or as a background task you're notified about. If it times out, run the **same** command again. Don't switch to manual polling.
- `ci-exit=0` means every check passed. Go to Phase 8.
- **Anything else:** print only the checks that didn't pass.
  ```bash
  gh pr checks <N> --json name,bucket,link --jq '.[] | select(.bucket!="pass" and .bucket!="skipping") | "\(.bucket)\t\(.name)\t\(.link)"'
  ```
  - If it prints nothing (no checks were registered yet), wait once more with the command above.
  - For a `fail`, read only the end of the failing log:
    ```bash
    gh run view <run-id> --log-failed | tail -n 60
    ```
    - **Clearly an infrastructure flake** (runner, network, registry): re-run once with `gh run rerun <run-id> --failed`, then wait again.
    - **A small fix** (lint, a type error, a test): fix it the Phase 5 way (one-line commit, `make check`, `make test`, plain push) and wait again.
    - **Otherwise**, or after **2 fix/re-run rounds**: post the failure as requested changes (Phase 6A), report, and **stop**.

## Phase 8: Pre-merge sanity check

```bash
gh pr view <N> --json state,mergeable,headRefName,headRefOid,closingIssuesReferences
```

- `headRefOid` must equal the last commit you reviewed or pushed. If someone else pushed in the meantime, review those new commits (Phases 4–7, quickly when they're small) before merging.
- If the PR is `CONFLICTING`, resolve it as in Phase 5 step 2, then wait for CI again.

## Phase 9: Merge

Merge exactly the verified commit with a merge commit, which keeps the PR's one-line conventional commits and deletes the branch locally and remotely:

```bash
gh pr merge <N> --merge --delete-branch --match-head-commit <verified-sha>
```

## Phase 10: Clean up everything

1. **Close the linked issue(s)** if merging didn't close them automatically:
   ```bash
   gh issue view <n> --json state --jq .state
   gh issue close <n> --comment "Implemented in #<N>."
   ```
2. **Remove every leftover:**
   ```bash
   git switch main && git pull --ff-only
   git push origin --delete <headRefName> 2>/dev/null || true   # if the remote branch still exists
   git branch -D <headRefName> 2>/dev/null || true              # if the local branch still exists
   git worktree prune
   git fetch origin --prune
   ```
3. **Verify:** `git ls-remote --heads origin <headRefName>` prints nothing, `gh pr view <N> --json state` returns `MERGED`, and every linked issue is `CLOSED`.

## Phase 11: Report

Give the user a short summary:
- **The verdict:** merged, or changes requested.
- **The acceptance-criteria table.**
- **Your fixes:** the commits you pushed.
- **What you verified:** `make check`, `make test`, CI, and any manual run.
- **The follow-ups.**
- **For a merge:** the merge commit, the issues closed, and the branches deleted.

---

**Always:** push only to the PR's own branch, use plain pushes, and keep commits one-line conventional with no co-author trailer.
**Never:**
- push to `main`
- force-push
- merge over a failing or pending check
- use `--admin` to bypass checks
- make large or out-of-scope changes on someone's branch; send those back instead
