# Changelog

All notable changes to CareerOS. Format loosely follows
[Keep a Changelog](https://keepachangelog.com).

## [Unreleased]

The product is in active development. See the
[GitHub commit history](https://github.com/msrishav-28/career-os/commits/main)
for the head of main. The entries below mark the four production-
readiness phases shipped in May 2026.

## [Phase 4] — 2026-05-22 — Operational maturity

Two commits: `44b1e1c`, `31cfb5a`.

**Added**

- **LLM cost ledger** (`backend/llm/ledger.py` + Alembic `0005_llm_calls`):
  per-call audit row with token breakdown, cost USD, latency, RLS-protected.
  New `GET /api/account/usage` returns today / 7d / 30d totals + per-tier
  breakdown + budget status.
- **Contact idempotency** (`alembic/versions/0006_contact_idempotency`):
  partial-unique index on `(user_id, source_url)`. `contacts_repo.create`
  upserts via `ON CONFLICT DO UPDATE` — discovery re-runs no longer dupe.
- **Authorization regression tests** (`tests/test_authz.py`, 11 tests):
  cross-tenant 404 verified on every protected route; structural guards
  on `BaseRepository.get/update/delete` signatures via `inspect`.

**Changed**

- **Celery retries**: `task_annotations` apply `autoretry_for=
  (TransientError,)`, `retry_backoff=True`, `retry_jitter=True`,
  `max_retries=5`. `task_acks_late=True` + `task_reject_on_worker_lost=True`.
- **Rate limiter** flipped from fail-open to fail-soft with a 60s circuit
  breaker — Redis blips log to Sentry instead of silently disabling the
  limiter; sustained outages flip to fail-closed (503).
- **Sentry PII scrubbing**: `before_send` hook drops Authorization
  headers, cookies, query strings, request bodies on `/auth/*`,
  `/api/account/sessions/*`, `/api/profile/store`,
  `/api/onboarding/resume`; `user.ip_address` stripped.
- **Page migration to SWR**: contacts and messages pages now use
  `useContacts` / `usePipelineSummary` / `usePendingMessages` +
  optimistic mutation helpers — instant UI updates with automatic
  rollback on server rejection.
- **Pydantic 2.11 compat**: bare `Dict`/`List[Dict]` annotations in
  domain models replaced with `Dict[str, Any]` / `List[Dict[str, Any]]`.

## [Phase 3] — 2026-05-20 — Frontend resilience & legacy auth cleanup

Two commits: `690a846`, `bcd393f`.

**Added**

- **Error boundaries**: `app/error.tsx`, `app/dashboard/error.tsx`,
  `app/not-found.tsx`. Real fallback UI with retry + back-to-dashboard +
  Sentry-aware "Report this".
- **Zod schemas** (`lib/schemas.ts`): single source of truth for every
  API shape. `lib/api.ts` retyped end-to-end — no more
  `Record<string, unknown>` payloads.
- **SWR data layer** (`lib/swr.ts`): hooks for every list endpoint,
  stable cache keys, optimistic mutation helpers (
  `useContactMutations.createOptimistic`,
  `useMessageMutations.approveOptimistic / rejectOptimistic`).
- **Accessible Modal primitive** (`components/ui/Modal.tsx`): wraps
  `focus-trap-react`, adds `role=dialog aria-modal aria-labelledby`,
  Esc/backdrop close, body scroll lock, focus restoration. Retrofitted
  3 inline modal sites.
- **Multi-device sessions UI**: new `backend/api/routes/account.py`
  (`GET/DELETE /api/account/sessions`) using Supabase admin SDK with
  ownership re-verification. Settings → Account → Active devices panel
  lists each session with per-device sign-out + bulk sign-out.
- **Alembic 0004_profiles**: dedicated `profiles` table replacing the
  legacy `users.profile_data`/`users.settings` JSONB blobs, with RLS.
- **`docs/ARCHITECTURE.md` + rewritten `VISUAL_DNA.md`**: canonical
  references for system shape and design system.

**Changed**

- **Contrast pass**: `text-white/30,/40` → `text-white/60` across
  every dashboard page. All meaningful content text now meets WCAG-AA
  (≥4.5:1 contrast on the obsidian background).

**Removed**

- **Custom-JWT auth code**: `backend/auth/jwt.py`,
  `backend/auth/routes.py`, `backend/db/users_repo.py`, the legacy
  fallback branch in `auth/dependencies.py`, the `auth_router` mount in
  `api/main.py`. Supabase Auth is now the only identity source.
- **CrewAI tool wrappers**: all five `backend/tools/*.py` files (only
  invoked by the deleted Agent factories).

## [Phase 2] — 2026-05-18 — AI stack modernization + hosting move

Two commits: `3e5a005`, `cb03e69`.

**Added**

- **`backend/llm/`** module: `cost.py` (price book), `budget.py`
  (Redis-backed per-user daily $ cap with `BudgetExceeded` exceptions),
  `router.py` (tiered Anthropic primary / OpenAI fallback with automatic
  prompt caching). Per-call cost: Haiku triage ~$0.029, Sonnet outbound
  ~$0.016 with cache hits.
- **`fly.toml` + `fly.worker.toml`**: backend (always-on) + worker
  (worker + beat processes). Always-on free tier.
- **`frontend/Dockerfile`**: multi-stage Alpine build, `output:
  'standalone'` for ~150MB runtime images.
- **Alembic `0003_vector_embeddings`**: RLS-protected `vector_embeddings`
  table replaces the per-user LangChain `langchain_pg_embedding` /
  `langchain_pg_collection` pair.

**Changed**

- **Drop LangChain / CrewAI / ChromaDB / Selenium**. Bump Anthropic SDK
  to 0.40 (Claude 4.x + prompt caching), OpenAI to 1.50, Sentry to 2.14,
  Pydantic to 2.9. Add LangGraph 0.2.34, tiktoken, supabase-py.
- **Agents → prompt builders + cacheable system prompts**. Each module
  exports a `*_SYSTEM_PROMPT` constant; the crews call
  `router.complete_sync()` directly.
- **`services/vector_service.py`**: direct pgvector + OpenAI embeddings
  SDK. No LangChain wrapper.
- **`docker-compose.yml`**: Postgres switched to `ankane/pgvector:v0.5.1`.
  Backend runs `alembic upgrade head && uvicorn` on boot.
- **CI gates** real: removed `|| true` cheats from black/flake8/eslint
  steps. Added `tsc --noEmit` and `eslint --max-warnings 0` to the
  frontend job. CI now spins up Postgres + pgvector + Redis services.
- **Deploy pipeline**: Railway → Fly.io. Migrations as Fly
  `release_command`. Post-deploy `/health` smoke check (60s polling).
  Vercel deploy depends on backend deploy.

**Removed**

- `render.yaml`, `railway.json`, root `Dockerfile.backend`, root
  `vercel.json` (kept `frontend/vercel.json`).

## [Phase 1] — 2026-05-15 — Critical security + Supabase Auth migration

Two commits: `01cb218`, `ed86035`.

**Added**

- **Supabase JWT verifier** (`backend/auth/supabase.py`): HS256 against
  `SUPABASE_JWT_SECRET`, audience check, claim extraction including
  Google identity fields.
- **Supabase frontend wiring** (`lib/supabase/{client,server,middleware}.ts`):
  browser + Server Components + edge middleware variants via
  `@supabase/ssr`.
- **REAL server-side route protection**: `frontend/middleware.ts`
  redirects unauth users to `/login` server-side before any page
  renders. Replaced the previous theatre that read a cookie the app
  never set.
- **`/auth/callback` route**: handles the Google OAuth code exchange.
- **Alembic skeleton** + migrations `0001_baseline` (schema from
  `setup_db.sql`) + `0002_rls` (FORCE row-level security on every
  domain table + `auth.uid()` helper that runs on both Supabase and
  local Postgres).
- **Global FastAPI exception handler**: catches uncaught exceptions,
  returns `{"detail": "Internal error", "request_id": "<uuid>"}`,
  sends full context to Sentry with the request id as a tag.
- **Prompt-injection defenses** (`backend/utils/prompt_safety.py`):
  `ud()` wraps untrusted fields in `<ud>...</ud>` tags, scrubs
  closing tags + role markers, truncates at 2000 chars. Every agent
  prompt builder uses it.

**Changed**

- **`BaseRepository.get/update/delete` require `user_id`** and filter
  SQL on both `id AND user_id_column`. Defense in depth alongside RLS.
- **CORS**: drop `["*"]` fallback. Require `ALLOWED_ORIGINS` in
  production (validator throws on startup if unset).
- **`SECRET_KEY` / `DATABASE_URL` / `ALLOWED_ORIGINS`** required in
  production via Pydantic field validators — startup aborts on the
  dev defaults.
- **Health check** wrapped in `asyncio.wait_for(2s)` per dependency.

**Fixed**

- **Cross-tenant data exposure**: `GET/PUT /api/contacts/{id}`,
  `PUT /api/opportunities/{id}` had no `current_user` dependency and
  no user_id repo filter. Verified by direct file read. Closed by
  adding both layers + the regression tests in Phase 4.
- **`/api/system/pause` was global**: any authenticated user could
  halt the message pipeline for every user. Now per-user Redis keys.
- **`_extract_resume_data` overwrote the Redis blob**: dropped
  `user_id`, broke the ownership check on the next status read. Fixed
  to merge into the existing blob.
- **`AnalysisLoader` interval leak**: `useState(() => { setInterval... })`
  stored the cleanup function as state and never cleaned up. Switched
  to `useEffect`.
- **`hashed_password` leaked via `GET /api/profile/`**. Scrubbed.

## Prior history

The repository existed before Phase 1 with an initial scaffold; that
work is in commit `6583db6` ("Initial commit — CareerOS rewrite") and
the chores that followed. The four phases above are the first
production-readiness pass.
