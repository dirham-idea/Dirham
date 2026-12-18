# lawyer/AGENTS.md — Dirham Avocat (the lawyer's phone app)

This adds to the root [`AGENTS.md`](../AGENTS.md).

A separate product from `frontend/`: a mobile-first PWA a lawyer opens during the first meeting with a client. It shares **no code** with `frontend/` and has its own look. It only talks to the backend, through `src/api.ts`:
- `/auth/*`: the same accounts as Dirham (cookie session).
- `/legal-cases/*`: the case, from the meeting notes to an opened chantier (`backend/app/api/legal_cases.py`, catalog in `backend/app/services/legal_case_catalog.py`).

## Shape
- Four screens in `src/screens/`: `Login`, `Cases`, `NewCase` (the meeting: notes + browser dictation), `Case` (1. key points, 2. facts, 3. open the case).
- `src/router.ts`: the path is the state (no router library). `src/ui.tsx`: the few shared pieces. `src/styles.css`: the tokens (paper, ink, one gold accent, one tint per highlight kind).
- PWA: `public/manifest.webmanifest` + `public/sw.js` (app shell only, API never cached), registered in production builds.

## Rules
- Mobile first: one hand, 44px+ targets, the main action in the bottom bar.
- French first with Arabic labels; `dir="auto"` on anything the user or the client wrote.
- Never show a reading, a check or a deadline the backend didn't return. A failed reading is shown as failed, never as "nothing found".
- Keep it simple: a new dependency needs a reason.

## Commands
- `pnpm dev` (port 3012) · `make up` serves it on :3012 · `make check-lawyer` (typecheck + build).
- `VITE_API_BASE_URL` (backend), `VITE_DIRHAM_WEB_URL` (the dashboard, for "Voir dans Dirham").
