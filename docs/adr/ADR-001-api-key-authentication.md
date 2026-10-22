# ADR-001: Use Static API Key Authentication (not JWT/OAuth2) for Initial Backend Hardening

**Status:** Accepted
**Date:** 2026-07-29

## Problem

The FastAPI backend (`backend/main.py` and its routers) had no authentication.
Every endpoint — resume upload, ATS scoring, salary prediction — was callable
by anyone who could reach the host. This was already flagged as a risk in
`SYSTEM_STATUS_REPORT.md` and blocks any public or staging deployment.

## Alternatives considered

| Option | Why not (yet) |
|---|---|
| **No auth (status quo)** | Insecure the moment the API is reachable beyond localhost. |
| **JWT / OAuth2 with a user store** | Requires a user table, login/token-issuance endpoint, and refresh handling. This build has no database-backed user model or auth tables at all — introducing one just to gate three endpoints would be disproportionate to the problem, and would add a schema/migration surface this project doesn't otherwise have. |
| **API key in the query string** | Leaks into server access logs, browser history, and `Referer` headers on outbound links. Rejected on that basis alone. |
| **Network-level restriction only (VPC / security group / IP allowlist)** | A reasonable complement, but it's an infrastructure decision, not an application-layer one, and doesn't help authorize external API consumers who legitimately need access from varied networks. |
| **Static API key via header, constant-time comparison** | **Selected.** See below. |

## Why API Key authentication was selected

- Matches the actual size of the problem: a single-service backend with no
  concept of individual users yet, being hardened for staging/limited
  external use — not a multi-tenant product needing per-user sessions.
- Zero schema or database changes required.
- Implementation is a single new module (`backend/auth.py`) plus one
  dependency injection per protected route — auditable in minutes.
- Trivial to rotate: change the `API_KEY` environment variable and redeploy.
  No token blacklist or session store needed.

## Why JWT/OAuth2 was not selected yet

- JWT and OAuth2 solve problems this project doesn't have yet: per-user
  identity, login flows, token expiry/refresh, and scoped permissions.
  Building that machinery now, with no users table to back it, would mean
  either faking claims or building a user store purely to support the auth
  layer — backwards from how the rest of this codebase evolved (data
  pipeline and models came first; the API is a thin serving layer on top).
- Every extra moving part (issuer, signing keys, refresh tokens, revocation)
  is a maintenance and portfolio-review liability with no present payoff.
- The moment a real user concept exists (planned alongside the
  Postgres-backed build referenced in project notes), JWT/OAuth2 becomes
  the right choice — this ADR explicitly defers to that point rather than
  ruling it out.

## Decision

Implement a single shared secret, delivered via an `X-API-Key` request
header, validated with `secrets.compare_digest` (constant-time), read from
the `API_KEY` environment variable. Applied as a FastAPI dependency
(`Depends(verify_api_key)`) on `resume`, `ats`, and `salary` routers.
`/health` remains unauthenticated so orchestrators/monitors can probe it
without credentials.

## Trade-offs

**Pros:** near-zero implementation cost; no schema/DB changes; easy
rotation; isolated in one module; doesn't touch business logic.

**Cons:** one shared secret, not per-user — no individual identity, no
per-caller revocation, no scopes, no expiry. Anyone holding the key has
full access to every protected endpoint. Rotating the key invalidates
access for *every* consumer simultaneously, not just one.

## Consequences

- Every current and future consumer of the HTTP API must supply the
  `X-API-Key` header — documented in `README.md` and `HOW_TO_RUN.md`.
- The Streamlit UI is unaffected today because it calls the ML modules
  in-process rather than over HTTP (see `frontend_streamlit/pages/*.py`) —
  this is worth re-checking if that ever changes.
- `allow_credentials` in CORS was set to `False` (paired fix, see
  `backend/main.py`) since header-based auth doesn't require CORS
  "credentials" mode, resolving a spec conflict that existed alongside the
  previous wildcard origin.

## Migration strategy: API Key → JWT/OAuth2

Routers depend on the dependency **callable** (`Depends(verify_api_key)`),
never on its internals — this is the seam the migration uses:

1. Introduce a user/client table (arrives with the planned Postgres layer).
2. Add a login/token endpoint issuing JWTs (e.g. via
   `fastapi.security.OAuth2PasswordBearer`).
3. Replace the body of `verify_api_key` — or add a parallel
   `get_current_principal` dependency returning a claims object instead of
   `None` — with JWT decode/verify logic.
4. Swap `Depends(verify_api_key)` for `Depends(get_current_principal)` in
   each router's signature (a one-line change per route).
5. Support both schemes during a transition window if needed (check for
   `X-API-Key` first, fall back to `Authorization: Bearer <jwt>`), then
   retire the static key once all consumers have migrated.

No business logic in `resume.py`, `ats.py`, or `salary.py` changes at any
step — only the import and the dependency passed to `Depends(...)`.

## Estimated migration effort

| Step | Effort |
|---|---|
| User/client table + migration | 0.5–1 day (assuming the Postgres layer already exists per the broader project roadmap; more if it doesn't) |
| Login/token issuance endpoint | 0.5 day |
| JWT validation dependency (`backend/auth.py` rewrite) | 2–4 hours |
| Swap `Depends(...)` across 3 routers | < 1 hour |
| Update docs (README/HOW_TO_RUN) + tests | 2–3 hours |
| **Total** | **~2–3 days**, most of it in the user/token infrastructure, not the router changes |
