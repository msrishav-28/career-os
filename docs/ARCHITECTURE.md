# Architecture

The shape of CareerOS as of Phase 4. Read this once before changing
anything structural — it captures the load-bearing constraints
(Supabase as the auth root, RLS as the security floor, the LLM
router as the only LLM call site, the budget tracker as the cost
floor) so a future change doesn't accidentally remove one of them.

## Monorepo layout

```
career-os/
├── backend/               FastAPI + Celery + Alembic
│   ├── api/
│   │   ├── main.py        app entry: middleware, exception handler, router mounts
│   │   └── routes/        one module per /api/<resource>/* surface
│   ├── auth/
│   │   ├── supabase.py    Supabase JWT verifier (HS256 + JWKS)
│   │   └── dependencies.py FastAPI `get_current_user` dep
│   ├── agents/            prompt builders + cacheable system prompts
│   ├── crews/             OutreachCrew + DiscoveryCrew (thin LLM-call wrappers)
│   ├── llm/
│   │   ├── router.py      THE one front door for all LLM calls
│   │   ├── budget.py      per-user daily $ cap (Redis)
│   │   ├── cost.py        price book per model
│   │   └── ledger.py      llm_calls audit table writer
│   ├── db/
│   │   ├── session.py     async engine + per-request JWT claims push for RLS
│   │   ├── base_repo.py   generic CRUD with user_id-scoped get/update/delete
│   │   └── *_repo.py      one repo per table
│   ├── security/
│   │   ├── rate_limit.py  fail-soft limiter + 60s circuit breaker
│   │   └── encryption.py  Fernet wrapper for LinkedIn tokens at rest
│   ├── services/
│   │   ├── vector_service.py  pgvector + OpenAI embeddings (no LangChain)
│   │   ├── redis_service.py   sync Redis wrapper
│   │   ├── proxy_service.py   scrape proxy fallbacks
│   │   ├── sync_service.py    contact sync between Postgres + pgvector
│   │   └── feature_flags.py
│   ├── tasks/
│   │   ├── celery_app.py     global retry/idempotency annotations
│   │   ├── agent_tasks.py    async LLM-bound jobs
│   │   └── scheduled_tasks.py periodic discovery/send/analyze
│   ├── alembic/versions/  0001..0006 migrations
│   ├── tests/             pytest (test_authz / test_agents / test_auth)
│   ├── utils/prompt_safety.py  <ud>...</ud> wrapper + injection scrub
│   └── config/settings.py     typed env contract
├── frontend/              Next.js 14 App Router
│   ├── app/
│   │   ├── layout.tsx     root + AuthProvider + Toaster
│   │   ├── error.tsx      root error boundary
│   │   ├── not-found.tsx  404
│   │   ├── (auth pages)   login/, signup/, auth/callback/
│   │   └── dashboard/     protected pages + dashboard error boundary
│   ├── components/
│   │   ├── AuthProvider.tsx  Supabase user context
│   │   └── ui/               design-system primitives (see VISUAL_DNA.md)
│   ├── lib/
│   │   ├── supabase/      browser/server/middleware Supabase clients
│   │   ├── api.ts         axios + Supabase token + 401 retry
│   │   ├── schemas.ts     zod single-source-of-truth API shapes
│   │   ├── swr.ts         list hooks + optimistic mutation helpers
│   │   └── hooks.ts       useProtectedRoute + useSystemStatus (SWR-backed)
│   └── middleware.ts      REAL server-side route protection
├── docker-compose.yml     local dev stack
├── fly.toml               careeros-api Fly.io config
└── fly.worker.toml        careeros-worker Fly.io config
```

## Request flow

A typical "approve a message" click:

```
Browser
  │  cookie: sb-<ref>-auth-token (httpOnly, Secure in prod)
  ▼
Vercel edge (frontend/middleware.ts)
  │  - reads Supabase cookie via @supabase/ssr
  │  - refreshes if near expiry
  │  - 302 to /login if no session
  ▼
Next.js dashboard page (Client Component)
  │  - useMessageMutations().approveOptimistic(id)
  │  - SWR updates cache immediately, schedules POST
  ▼
axios client (frontend/lib/api.ts)
  │  - reads access_token via supabase.auth.getSession()
  │  - Authorization: Bearer <jwt>
  │  - on 401: supabase.auth.refreshSession() + retry once
  ▼
Fly.io load balancer → uvicorn worker (backend/api/main.py)
  │  RequestIDMiddleware stamps X-Request-ID
  │  CORS validates Origin against ALLOWED_ORIGINS
  ▼
Depends(get_current_user) (backend/auth/dependencies.py)
  │  - extract token from header or sb-*-auth-token cookie
  │  - verify against SUPABASE_JWT_SECRET (HS256)
  │  - stamp request.state.user_id
  ▼
Route handler (backend/api/routes/messages.py::approve_message)
  │  - messages_repo.update(session, id, user_id, {status: approved})
  ▼
SQLAlchemy async session → Supabase Postgres
  │  WHERE id = :id AND user_id = :user_id
  │  RLS owner policy fires too (defense in depth)
  ▼
On success:
  - dispatch_webhook_event("message.approved", ...)
  - return JSON envelope { success, data }

Global exception handler catches anything that fell out and returns
{ detail: "Internal error", request_id: <uuid> } with the trace
going to logs + Sentry (with the request_id as a tag).
```

## Auth + RLS model

The system has **two independent layers** enforcing tenant isolation.
Both have to hold for a cross-tenant attack to succeed.

### Layer 1: route dependency

Every protected route's handler signature includes
`current_user: CurrentUser = Depends(get_current_user)` and every
repo call passes `current_user["id"]` as the scoping parameter.

```python
@router.get("/{contact_id}")
async def get_contact(
    contact_id: str,
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user),
):
    contact = await contacts_repo.get(
        session,
        uuid.UUID(contact_id),
        uuid.UUID(current_user["id"]),  # <- second arg, scoping
    )
    if not contact:
        raise HTTPException(404, "Contact not found")
    return contact
```

`BaseRepository.get/update/delete` require `user_id` and filter SQL
on both `id AND user_id_column`. Three pytest tests (`test_authz.py
::TestRepoOwnershipScoping`) use `inspect.signature` to assert this
contract — if a refactor drops the parameter, CI fails.

### Layer 2: Postgres RLS

Every domain table (`contacts`, `campaigns`, `messages`,
`opportunities`, `activity_log`, `agent_insights`,
`webhook_endpoints`, `vector_embeddings`, `profiles`, `llm_calls`)
has RLS enabled with `FORCE` and an owner policy:

```sql
CREATE POLICY <table>_owner ON <table>
  FOR ALL
  USING (user_id = auth.uid())
  WITH CHECK (user_id = auth.uid());
```

`auth.uid()` reads from `current_setting('request.jwt.claims',
true)::jsonb ->> 'sub'`. `db.session.set_session_user(user_id)` pushes
that value into the Postgres session per-request (the
`get_db_session_with_user` dependency in `db/session.py`).

For RLS to fire on application traffic, the backend would need to
exchange the user's JWT for a Postgres role. Today the backend
connects with the service-role connection string (RLS-bypassing) and
relies on Layer 1 — RLS is the safety net for *direct* Postgres
access (Supabase dashboard queries, support scripts, etc.). The
plumbing for per-request JWT pass-through is in place; flipping it
on is a one-line change in `get_db_session` once we've stress-tested
the latency cost.

## LLM router

`backend/llm/router.py` is the **only** code in the backend allowed
to call Anthropic or OpenAI. Everything else goes through it.

```
caller (route handler or Celery task)
  │
  ▼
router.complete(tier=Tier.OUTBOUND, user_id=..., cached_system=..., messages=[...])
  │
  ├─ _estimate_input_tokens(...)
  ├─ _estimate_call_cost(tier, est_in, max_tokens)
  ├─ budget.check_before_call(user_id, est_cost)  ─── raises BudgetExceeded → 429
  │
  ├─ _call_anthropic(model=tier->Anthropic)
  │     ├── attaches cache_control: ephemeral to cached_system
  │     └── on transient 5xx → _call_openai(model=tier->OpenAI fallback)
  │
  ├─ budget.record_actual(user_id, reply.cost_usd)
  ├─ ledger.record_call(...)                       ─── async, best-effort
  └─ return LLMReply
```

### Tier map

| Tier | Anthropic model | OpenAI fallback | Use when |
| --- | --- | --- | --- |
| `TRIAGE` | `claude-haiku-4-5` | `gpt-4o-mini` | Scoring, classification, follow-up analysis, discovery output. |
| `OUTBOUND` | `claude-sonnet-4-7` | `gpt-4o` | Generating outreach messages. Higher quality bar. |
| `BATCH` | `claude-haiku-4-5` (Batch API) | `gpt-4o-mini` | Async bulk-discovery jobs. 50% discount. |

### Prompt caching

The `cached_system` parameter is wrapped with
`cache_control: {type: "ephemeral"}` so Anthropic returns a
`cache_read_input_tokens` count on the next call with the same prefix.
Each agent module exports a `*_SYSTEM_PROMPT` constant that the crews
feed in — these are large enough to clear Anthropic's caching minimum
(~1024 tokens) and stable enough to hit the cache repeatedly.

Per-call cost with 90% cache hits, May 2026 prices:

- Haiku triage: ~$0.029 (10k input + 90k cached + 2k output)
- Sonnet outbound: ~$0.016 (2k input + 8k cached + 0.5k output)

## Data model

```
auth.users (Supabase-owned)
  └── profiles (1:1)            display_name, avatar_url, settings JSONB, profile_data JSONB

contacts                        primary CRM table
  ├── (user_id, source_url)     partial-unique → upsert on discovery re-run
  ├── campaigns_id              optional grouping
  └── messages (1:N)            drafts/sent/replied tracking

messages                        outbound message log
  ├── contact_id (CASCADE)
  ├── campaign_id (SET NULL)
  └── status state machine:     draft → approved → sent → opened → replied
                                                   ↘ rejected

opportunities                   jobs, internships, research, partnerships
campaigns                       grouping for messages + analytics
activity_log                    audit trail (system_pause, system_resume, etc.)
agent_insights                  AI-generated dashboard insights
webhook_endpoints               outgoing webhook registrations
vector_embeddings               pgvector(1536) — user_profile / outreach_templates / network_knowledge collections
llm_calls                       per-call audit ledger (phase 4)
```

Every table has `user_id UUID` and an RLS owner policy. The
`vector_embeddings` table additionally has a `collection TEXT` column
so a single table serves all three sub-stores (user_profile,
outreach_templates, network_knowledge) without per-user table
explosion.

## Failure modes + degradation

| Failure | Behavior |
| --- | --- |
| Anthropic 5xx | OpenAI fallback in `router.py`. Same call signature. Cost re-priced for the model that actually answered. |
| Redis brief outage | Rate limiter logs to Sentry and allows the request (fail-soft). |
| Redis sustained >60s outage | Rate limiter flips to fail-closed (503 with Retry-After). Process-local circuit breaker. |
| Budget exhausted | `BudgetExceeded` → 429 with retry-after = seconds-until-midnight-UTC. |
| Supabase Auth misconfigured | `get_current_user` returns 503 (not 401) so it's obvious to operators. |
| DB query timeout in `/health` | `asyncio.wait_for(2s)` per check; endpoint always returns within ~4s. |
| Sentry not installed | All `sentry_sdk` imports are guarded; app boots fine without it. |
| Ledger write fails | `record_call` swallows exceptions — user request still succeeds. |

## CI/CD

`.github/workflows/ci.yml` runs on every PR:

1. **secret-scan** (Gitleaks)
2. **test-backend** — Postgres + pgvector + Redis services. `alembic
   upgrade head` against the test DB, then `pytest` with coverage,
   then `black --check` and `flake8` as real gates.
3. **test-frontend** — `npm ci`, `eslint --max-warnings 0`, `tsc --noEmit`, `npm run build`.

`.github/workflows/deploy.yml` runs on push to main:

1. `flyctl deploy` for the API app (Alembic runs as `release_command`)
2. `flyctl deploy` for the worker app
3. Post-deploy `/health` poll (60s budget) — fails the workflow if API never returns 200
4. `vercel-action` for the frontend (depends on backend deploy success)

## Where things live in code

| If you want to change... | Look in |
| --- | --- |
| What model serves which tier | `backend/llm/router.py::_ROUTING` |
| Per-user daily $ cap | `backend/llm/budget.py::DEFAULT_DAILY_CAP_USD` |
| LLM prices | `backend/llm/cost.py::_ANTHROPIC` / `_OPENAI` |
| Allowed CORS origins | `backend/config/settings.py::ALLOWED_ORIGINS` env (validator enforces in prod) |
| What an agent prompts | `backend/agents/<agent>_agent.py` — system prompt + per-call builder |
| Untrusted-data wrapper | `backend/utils/prompt_safety.py::ud()` |
| Tenant isolation contract | `backend/db/base_repo.py` (get/update/delete) + RLS policies in `alembic/versions/0002_rls.py` |
| Frontend cache behavior | `frontend/lib/swr.ts::swrKeys` + the per-list `use*` hook |
| Design system token | `frontend/tailwind.config.ts` + `frontend/app/globals.css` |
