# frontend/AGENTS.md — React SPA

This adds to the root [`AGENTS.md`](../AGENTS.md). Product rules live in [`docs/PRD.md`](../docs/PRD.md).

**Design system: read [`DESIGN.md`](DESIGN.md) before any UI change.** It covers tokens and their roles, the island/pill visual language, component recipes, states, motion, accessibility (measured contrast), voice and known design debt. Light theme only.

## Stack
React 19 · Vite 7 · TypeScript strict · TanStack Router (file-based) and TanStack Query v5 · Tailwind v4 · shadcn/ui (`src/components/ui`) · zustand (small UI stores) · sonner (toasts) · motion · **Phosphor icons only** (`@phosphor-icons/react`, `*Icon` exports).

## Layout & patterns
- `src/routes/`: file-based routes. `(app)/` is the authenticated shell. `src/routeTree.gen.ts` is **generated** by the router plugin; never edit it.
- `src/actions/<domain>.ts`: typed API clients built on `api` from `actions/api.ts` (cookie auth via `credentials: "include"`, refresh-on-401). Types for backend payloads live here, so **reuse them; don't redeclare local `interface Clause`-style copies** (that drift broke `tsc` once).
- `src/actions/hooks/use-<domain>.ts`: React Query hooks with key factories (`contractKeys.detail(id)`). Mutations invalidate their keys and toast via `extractErrorMessage`. Handle 409 with `getVersionConflict`.
- `src/components/<feature>/`: feature components. `src/components/ui/`: shadcn primitives (add new ones with the shadcn CLI, don't hand-roll them).
- `src/lib/`: helpers. `ai-copilot-engine.ts`, `mocks.ts` and `draft-storage.ts` contain **local or mock logic**. Don't build new features on the mocks (PRD FR-AI-08).
- Backend URL comes from `VITE_API_BASE_URL` (default `http://localhost:8000`). It is inlined at build time.

## Rules
- No dead buttons: anything unavailable is disabled with a tooltip (PRD FR-UI-05). Every query has loading, error-with-retry and empty states.
- Never show AI output, verification or "treated" state that the backend didn't return.
- Path alias `@/` → `src/`. Use pnpm only.

## Commands
- `make check-frontend`: `pnpm install --frozen-lockfile`, `tsc --noEmit`, `vite build`.
- `pnpm dev` (port 3000 locally; `make up` serves it on :3001) · `pnpm add <pkg>`.
- **No frontend tests.** Don't add vitest, Playwright or testing-library files. Correctness is gated by `tsc` + `vite build` and by the backend's tests.
