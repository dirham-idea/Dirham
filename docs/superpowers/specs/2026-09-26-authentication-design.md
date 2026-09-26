# Authentication — design spec

Date: 2026-09-26
Status: approved, ready for implementation planning

## Problem

Contract Lifecycle Management has no authentication anywhere. Every backend
route (`contract`, `analytics`, `policy`, `suggestions`) is open with no
access control, and the frontend has no login/register flow — every app
route is reachable by URL with no gate. The codebase already has leftover
scaffolding for this (JWT settings, bcrypt/python-jose dependencies, a full
set of unused `Unauthorized`/`InvalidCredentials`/`EmailAlreadyInUse`/etc.
exception classes in `app/exceptions.py`, a `Token` pydantic model, and a
dead `/logout` link in the sidebar nav) — it was planned but never built.

## Scope

In scope: email + password registration and login, JWT access + refresh
tokens delivered as httpOnly cookies, a `get_current_user` dependency that
protects the existing API routers, and a frontend route guard that protects
every page under the `(app)` layout.

Out of scope (explicitly deferred, not because they're hard, but because
they're separable follow-on work): Google OAuth (despite `GOOGLE_CLIENT_ID`
already sitting in config), password reset via email, and role/permission
levels — every authenticated user has equal access for v1.

## Architecture

Session state lives entirely in two httpOnly cookies (`access_token`,
`refresh_token`) set by the backend. The frontend never reads or stores a
token in JS — it just sends `credentials: "include"` on every request and
lets the browser attach cookies automatically. This means an XSS bug can't
exfiltrate a session token, at the cost of needing CORS configured for
credentialed requests (see Config changes below).

Access tokens are short-lived (`ACCESS_TOKEN_EXPIRE_MINUTES`, already 30 in
settings). Refresh tokens are long-lived (`REFRESH_TOKEN_EXPIRE_DAYS`,
already 7). Both are stateless JWTs — no server-side session table, no
revocation list. This means a stolen refresh token remains valid until it
expires; acceptable for v1, called out explicitly as a known limitation
rather than silently accepted.

## Backend components

**`app/models/user.py`** — new Beanie `Document`:
```python
class User(Document):
    email: EmailStr          # unique, indexed
    hashed_password: str
    full_name: str
    created_at: datetime
```
Registered in `main.py`'s `init_beanie(document_models=[...])` alongside
`notification`, `Template`, `ContractDocument`.

**`app/services/auth_service.py`** — new module:
- `hash_password` / `verify_password` via `passlib.context.CryptContext(schemes=["bcrypt"])`
- `create_access_token(user_id)` / `create_refresh_token(user_id)` via
  `python-jose`, payload `{"sub": user_id, "type": "access"|"refresh", "exp": ...}`,
  signed with `settings.JWT_SECRET` / `settings.JWT_ALGORITHM`
- `decode_token(token, expected_type)` — raises `InvalidToken` on bad
  signature/type mismatch, `TokenExpired` on expiry (both already defined
  in `exceptions.py`)

**`app/dto/auth.py`** — new DTOs:
- `RegisterRequest{email: EmailStr, password: str (min_length=8), full_name: str}`
- `LoginRequest{email: EmailStr, password: str}`
- `UserResponse{id: str, email: str, full_name: str, created_at: datetime}`

**`app/api/auth.py`** — new router, `prefix="/auth"`, matching the existing
router convention (see `contract.py`, `policy.py`):
- `POST /auth/register` — creates `User` (409 `EmailAlreadyInUse` on
  duplicate), sets both cookies, returns `UserResponse`
- `POST /auth/login` — verifies password (`InvalidCredentials` on
  mismatch), sets both cookies, returns `UserResponse`
- `POST /auth/refresh` — reads `refresh_token` cookie, verifies type,
  issues a new access token cookie (and rotates the refresh cookie)
- `POST /auth/logout` — clears both cookies
- `GET /auth/me` — returns the current user via `get_current_user`

**`app/deps/deps.py`** (currently empty) — new `get_current_user`
dependency: reads `access_token` cookie, calls `decode_token(..., "access")`,
loads the `User` by id (`UserNotFound` if the user was deleted after the
token was issued), returns the `User`. Raises `Unauthorized` if the cookie
is missing entirely.

**Wiring protection** — in `main.py`, each of the four existing
`app.include_router(...)` calls for `contract_router`, `analytics_router`,
`policy_router`, `suggestions_router` gets
`dependencies=[Depends(get_current_user)]` added. No changes inside any
existing route handler. The new `auth_router` is included without that
dependency (its own routes handle their own auth state).

**Cookie flags**: `httponly=True`, `secure=(settings.ENV == "production")`,
`samesite="lax"`, `path="/"`, `max_age` matching each token's expiry.

## Config changes

`.env`'s `ALLOWED_ORIGINS` is currently
`http://localhost:3000,http://127.0.0.1:3000,*`. Starlette's `CORSMiddleware`
(already configured with `allow_credentials=True` in `main.py`) will echo
back a literal `*` as `Access-Control-Allow-Origin` when it's in the
origins list, and browsers reject that combined with credentialed
requests. Fix: drop the `*`, leaving just the two concrete localhost
origins.

## Frontend components

**`src/actions/auth.ts`** — new module: `register()`, `login()`, `logout()`,
`me()`, all calling `api.post`/`api.get` against `/auth/*`.

**`src/actions/api.ts`** — two changes:
1. `request()`'s fetch call gets `credentials: "include"`.
2. On a 401 response from any non-`/auth` endpoint, attempt one
   `POST /auth/refresh`, then retry the original request once. If the
   refresh also fails, propagate the original error (the route guard
   handles the redirect on next navigation).

**New routes** `src/routes/login.tsx`, `src/routes/register.tsx` — plain
forms outside the `(app)` layout group, calling `login()`/`register()` and
navigating to `/dashboard` on success.

**`src/routes/(app)/route.tsx`** — gets a `beforeLoad` that calls `me()`
(via the router's `queryClient`, so it's cached across navigations); on
failure, redirects to `/login`. This is the single gate protecting every
page under it: dashboard, contracts, policies, ai-chat, settings, profile.

**`src/components/layout/navigation.tsx`** — the `Logout` nav item
currently links to a `/logout` route that doesn't exist. Changing it from
a `Link` to a button that calls `logout()` then navigates to `/login`.

**`src/components/settings/profile/profile-header.tsx`** — replace the
hardcoded `mockUser` object with the real user from `me()`.

## Error handling

All error paths reuse exception classes already defined in
`app/exceptions.py` — no new exception types needed:
`EmailAlreadyInUse` (409), `InvalidCredentials` (401), `Unauthorized` (401),
`InvalidToken` (401), `TokenExpired` (401), `UserNotFound` (404). Password
length and email format are enforced by Pydantic field constraints on the
DTOs, surfaced as FastAPI's standard 422 validation errors (no custom
handling needed — `main.py` doesn't intercept `RequestValidationError`
today, and this doesn't change that).

On the frontend, `login.tsx`/`register.tsx` surface the extracted error
message (via the existing `extractErrorMessage` helper in `api.ts`) inline
in the form — no `window.alert`.

## Testing

Backend: new `backend/tests/test_auth.py` (pytest + `httpx.AsyncClient`,
run against the live dev-compose Mongo — `pytest-asyncio` is already a dev
dependency) covering: register success, duplicate email registration (409),
login with wrong password (401), login success sets cookies, `GET /auth/me`
without a cookie (401), `GET /auth/me` with a valid cookie (200), logout
clears cookies, and one protected route (e.g. `GET /contract`) rejecting an
unauthenticated request.

Frontend: manual verification via the running dev stack — register a user,
confirm cookies are set (httpOnly, not readable from `document.cookie`),
navigate directly to `/dashboard` while logged out and confirm redirect to
`/login`, log in and confirm redirect back, click Logout and confirm
redirect to `/login` and that `/dashboard` is no longer reachable.

## Known limitations (accepted for v1)

- No refresh-token revocation/blacklist — a stolen refresh token is valid
  until it expires (7 days).
- No rate limiting on `/auth/login` or `/auth/register` (brute-force
  protection is out of scope for this pass).
- No email verification on registration.
