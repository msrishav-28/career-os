# CareerOS

![Python](https://img.shields.io/badge/Python-3.11%2B-blue?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-14-black?style=for-the-badge&logo=next.js&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-007ACC?style=for-the-badge&logo=typescript&logoColor=white)
![Supabase](https://img.shields.io/badge/Supabase-3ECF8E?style=for-the-badge&logo=supabase&logoColor=white)
![Anthropic](https://img.shields.io/badge/Claude-4.x-cc785c?style=for-the-badge)
![License](https://img.shields.io/badge/License-MIT-green?style=for-the-badge)

**CareerOS** is an AI-driven career-acceleration SaaS. Upload your resume,
set your goals, and a tiered agent pipeline discovers opportunities,
generates personalized outreach, and tracks the entire CRM — leaving you
to do only the high-value interactions a human can't be replaced for.

## What's inside

- **Tiered LLM routing** — Claude Haiku 4.5 for triage/scoring, Claude
  Sonnet 4.7 only for outbound generation, OpenAI fallback on 5xx.
  Prompt caching on the stable system context drives per-active-user
  cost down to **$0.10–$0.50/month** at realistic usage.
- **Supabase Auth** — Google OAuth + email/password. Multi-device session
  management built in. Postgres Row-Level Security on every domain table.
- **Async agent pipeline** — Celery workers running discovery + scoring +
  outreach generation, with retries, exponential backoff, and
  `(user_id, source_url)` idempotency keys.
- **Production-grade safety** — global FastAPI exception handler (no
  stack-trace leaks), rate limiter with circuit breaker, per-user daily
  $ budget on LLM calls with hard cap, prompt-injection defenses on every
  agent prompt, full LLM call audit ledger.
- **Modern Next.js** — App Router, real server-side route protection,
  end-to-end zod-typed API client, SWR with optimistic mutations,
  accessible modals with focus-trap, WCAG-AA contrast.

## Stack

| Layer | Choice |
| --- | --- |
| Frontend | Next.js 14 (App Router) + Tailwind + zod + SWR |
| Backend | FastAPI + SQLAlchemy async + Alembic migrations |
| Auth | Supabase Auth (Google OAuth + email/password) |
| Database | Supabase Postgres + pgvector + RLS |
| Vector store | pgvector (same Postgres — no separate Chroma) |
| Cache + queue | Upstash Redis (broker for Celery + rate-limit window store) |
| LLM | Anthropic Claude 4.x (primary) + OpenAI (embeddings + fallback) |
| Observability | Sentry (optional) with PII scrubbing |
| Hosting | Fly.io (backend + worker) + Vercel (frontend) + Supabase + Upstash |

## Quick start

You need a Supabase project, an Anthropic API key, and an OpenAI API key.
See [GETTING_STARTED.md](GETTING_STARTED.md) for the step-by-step.

```bash
git clone https://github.com/msrishav-28/career-os.git
cd career-os
cp backend/.env.example backend/.env       # fill in real keys
cp frontend/.env.example frontend/.env.local

docker-compose up --build
# Frontend  -> http://localhost:3000
# Backend   -> http://localhost:8000
# API docs  -> http://localhost:8000/docs
```

The backend container runs `alembic upgrade head` on startup, so the
schema lands automatically.

## Documentation

| | |
| --- | --- |
| [GETTING_STARTED.md](GETTING_STARTED.md) | Local dev setup: Supabase project, env files, docker-compose. |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System shape: request flow, RLS model, LLM router tiering. |
| [docs/API.md](docs/API.md) | Real route surface — auto-checked against `backend/api/routes/`. |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Deploy to Fly.io + Vercel + Supabase + Upstash (cost-zero at MVP). |
| [docs/VISUAL_DNA.md](docs/VISUAL_DNA.md) | Design system reference. Every primitive, color, spacing, focus state. |
| [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md) | PR workflow, conventional commits, what to run before pushing. |
| [docs/ACCESSIBILITY_TESTING.md](docs/ACCESSIBILITY_TESTING.md) | A11y test plan + how to audit a new UI surface. |
| [docs/CHANGELOG.md](docs/CHANGELOG.md) | Release notes. |

## License

MIT — see [LICENSE](LICENSE).
