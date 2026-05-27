# Getting started

End-to-end local-dev setup for CareerOS. You'll need ~10 minutes and
free-tier accounts on Supabase, Anthropic, and OpenAI.

## Prerequisites

| Tool | Why |
| --- | --- |
| Docker + Docker Compose | Everything except the LLM providers runs in containers. |
| Node 20+ | Only if you want `npm run dev` outside Docker for hot reload. |
| Python 3.11+ | Same — only needed for running `pytest` or `alembic` locally. |
| A Supabase project | Auth, Postgres, Storage. Free tier. |
| An Anthropic API key | Primary LLM provider (Claude Haiku + Sonnet). |
| An OpenAI API key | Embeddings + fallback chat. |

## 1. Create the Supabase project

1. Go to <https://supabase.com> → **New project**.
2. **Authentication → Providers → Google**: enable Google OAuth. Add
   these redirect URLs:
   ```
   http://localhost:3000/auth/callback
   ```
   (Add your production URL later when you deploy.)
3. **Project Settings → API**: copy `Project URL`, `anon` key,
   `service_role` key.
4. **Project Settings → API → JWT Settings**: copy the JWT secret.

## 2. Clone and configure

```bash
git clone https://github.com/msrishav-28/career-os.git
cd career-os

cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
```

Fill in `backend/.env`:

```dotenv
# Supabase (from step 1)
SUPABASE_URL=https://<your-ref>.supabase.co
SUPABASE_ANON_KEY=eyJhbGciOiJ...
SUPABASE_SERVICE_ROLE_KEY=eyJhbGciOiJ...
SUPABASE_JWT_SECRET=<the JWT secret>

# Postgres — for local dev use the bundled compose Postgres.
# When you switch to the real Supabase Postgres, use the pooled URL from
# the Supabase project (postgres + asyncpg dialect).
DATABASE_URL=postgresql+asyncpg://postgres:postgres@postgres:5432/careeros

# Redis — bundled Redis in compose; use Upstash URL in prod.
REDIS_URL=redis://redis:6379/0

# LLM
ANTHROPIC_API_KEY=sk-ant-...
OPENAI_API_KEY=sk-...

# Required in production; harmless in dev
SECRET_KEY=<generate with: python -c 'import secrets; print(secrets.token_urlsafe(48))'>
ENVIRONMENT=development
ALLOWED_ORIGINS=http://localhost:3000
ADMIN_EMAILS=you@example.com
```

Fill in `frontend/.env.local`:

```dotenv
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_SUPABASE_URL=https://<your-ref>.supabase.co
NEXT_PUBLIC_SUPABASE_ANON_KEY=eyJhbGciOiJ...
```

## 3. Bring up the stack

```bash
docker-compose up --build
```

This brings up:

| Service | Port | Notes |
| --- | --- | --- |
| `postgres` | 5432 | `ankane/pgvector:v0.5.1` — pgvector + uuid-ossp preinstalled. |
| `redis` | 6379 | Celery broker + rate-limit windows. |
| `backend` | 8000 | FastAPI. Runs `alembic upgrade head` then `uvicorn` on boot. |
| `celery-worker` | — | Discovery + outreach pipeline. |
| `celery-beat` | — | Periodic schedule (every 6h discovery, hourly send window, etc.). |
| `frontend` | 3000 | Next.js 14 in dev mode. |

Wait for the backend container to log `Application startup complete`,
then open:

- Frontend → <http://localhost:3000>
- API docs → <http://localhost:8000/docs>
- Health → <http://localhost:8000/health>

## 4. Sign in

Hit <http://localhost:3000> — the middleware redirects unauthenticated
requests to `/login`. You can sign in via Google (recommended) or
email/password. New email/password accounts get a confirmation email
from Supabase; click the link to land on `/onboarding`.

## 5. (Optional) Run things outside Docker

You can run the backend and frontend on the host while keeping
Postgres + Redis in compose:

```bash
docker-compose up postgres redis
cd backend && alembic upgrade head && uvicorn api.main:app --reload --port 8000
cd frontend && npm install && npm run dev
```

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `alembic upgrade head` errors on `CREATE EXTENSION vector` | Make sure the Postgres image is `ankane/pgvector` (not vanilla `postgres:16`). |
| Login redirects loop | Check the `redirectTo` URL in Supabase → Auth → URL Configuration matches `http://localhost:3000/auth/callback`. |
| Backend 503 from `/api/account/sessions` | `SUPABASE_SERVICE_ROLE_KEY` not set. |
| 401 on every request | Frontend's `NEXT_PUBLIC_SUPABASE_*` values don't match the backend's `SUPABASE_JWT_SECRET`. They must come from the same Supabase project. |
| Frontend can't reach backend | Check `NEXT_PUBLIC_API_URL` — for compose it should be `http://localhost:8000`; inside containers the frontend talks to `http://backend:8000`. |

## What's next

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — system shape, request flow, RLS model.
- [docs/API.md](docs/API.md) — every route the backend exposes.
- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) — Fly.io + Vercel + Supabase + Upstash deploy guide.
- [docs/VISUAL_DNA.md](docs/VISUAL_DNA.md) — design system reference for any UI work.
