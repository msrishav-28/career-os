# Deployment guide

CareerOS production deploy is **Fly.io + Vercel + Supabase + Upstash**.
Every layer has a free tier that covers MVP traffic, so a brand-new
deploy costs $0/month until you have paying users.

| Layer | Service | MVP cost |
| --- | --- | --- |
| Frontend | Vercel Hobby | $0 |
| Backend API | Fly.io shared-cpu-1x (1 always-on VM) | $0 (within the 3-VM free tier) |
| Celery worker + beat | Fly.io shared-cpu-1x (1 VM, 2 processes) | $0 |
| Postgres + Auth + Storage | Supabase Free | $0 up to 500 MB / 50K MAU |
| Redis (broker + rate-limit) | Upstash Free | $0 up to 10K cmds/day |
| LLM | Anthropic + OpenAI | ~$0.10–$0.50 / active user / month |
| Error tracking (optional) | Sentry Developer | $0 up to 5K events / month |

## Prereqs

Install the Fly CLI:

```bash
curl -L https://fly.io/install.sh | sh
flyctl auth login
```

You'll also need accounts on:

- Supabase (production project — separate from dev)
- Upstash (Redis)
- Vercel (link to your GitHub fork)
- Anthropic + OpenAI (production API keys)
- Sentry (optional)

## 1. Production Supabase project

1. Create a new Supabase project. **Free tier is fine.**
2. **Authentication → Providers → Google**: enable OAuth, add
   redirect URLs:
   ```
   https://<your-vercel-prod-domain>/auth/callback
   ```
3. **Project Settings → Connection String**: copy the **pooled**
   connection string (port 6543, transaction mode). Rewrite the scheme
   to `postgresql+asyncpg://` for the backend's `DATABASE_URL`.
4. **Project Settings → API**: copy
   - `Project URL` → `SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_URL`
   - `anon` key → `SUPABASE_ANON_KEY` and `NEXT_PUBLIC_SUPABASE_ANON_KEY`
   - `service_role` key → `SUPABASE_SERVICE_ROLE_KEY` (keep this off the frontend)
5. **Project Settings → API → JWT Settings**: copy the secret →
   `SUPABASE_JWT_SECRET`.

## 2. Upstash Redis

Create a free Redis database. Copy the **REDIS_URL** (the `redis://`
form with credentials embedded) — that's your `REDIS_URL` secret.

## 3. Fly.io — backend API

The `fly.toml` at the repo root is configured for the API.

```bash
flyctl launch --no-deploy --copy-config --name careeros-api --region iad
```

Set every secret in one shot:

```bash
flyctl secrets set -a careeros-api \
  ANTHROPIC_API_KEY=sk-ant-... \
  OPENAI_API_KEY=sk-... \
  DATABASE_URL="postgresql+asyncpg://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:6543/postgres" \
  REDIS_URL="redis://default:<token>@<region>-redis.upstash.io:6379" \
  SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')" \
  SUPABASE_URL="https://<ref>.supabase.co" \
  SUPABASE_ANON_KEY="eyJ..." \
  SUPABASE_SERVICE_ROLE_KEY="eyJ..." \
  SUPABASE_JWT_SECRET="<jwt-secret>" \
  ALLOWED_ORIGINS="https://<your-vercel-prod-domain>" \
  ADMIN_EMAILS="you@example.com" \
  SENTRY_DSN=""   # leave blank to disable Sentry
```

Deploy:

```bash
flyctl deploy -a careeros-api
```

`fly.toml` runs `alembic upgrade head` as the **release_command**, so
migrations apply before any new machine accepts traffic. A failed
migration aborts the deploy — half-migrated state is impossible.

Verify:

```bash
curl https://careeros-api.fly.dev/health
# {"status":"healthy","environment":"production","checks":{"db":true,"redis":true}}
```

## 4. Fly.io — Celery worker + beat

```bash
flyctl launch --no-deploy --copy-config --name careeros-worker \
  --region iad --config fly.worker.toml
```

Reuse every secret from the API app (the worker needs the same DB,
Redis, LLM keys):

```bash
flyctl secrets list -a careeros-api -j | jq -r '.[].name' | \
  xargs -I{} sh -c 'val=$(flyctl ssh console -a careeros-api -C "printenv {}" 2>/dev/null); \
                    flyctl secrets set -a careeros-worker {}="$val"'
```

(Or set them manually if the loop above is fragile — the secret names
are the same as in step 3.)

```bash
flyctl deploy -c fly.worker.toml -a careeros-worker
flyctl status -a careeros-worker  # both `worker` and `beat` processes should show 1 running
```

## 5. Vercel — frontend

1. Import the repo into Vercel.
2. **Settings → Environment Variables** (Production + Preview):

   | Name | Value |
   | --- | --- |
   | `NEXT_PUBLIC_API_URL` | `https://careeros-api.fly.dev` |
   | `NEXT_PUBLIC_SUPABASE_URL` | `https://<ref>.supabase.co` |
   | `NEXT_PUBLIC_SUPABASE_ANON_KEY` | `eyJ...` |

3. **Settings → Build & Development Settings**: framework auto-detects
   as Next.js. Root directory: `frontend/`. Output directory: leave
   default. Install command: `npm install`. Build command: `npm run build`.
4. Deploy. Once live, copy the production URL into Supabase Auth →
   Providers → Google redirect list (in addition to the localhost one).

## 6. GitHub Actions auto-deploy

The repo ships with `.github/workflows/deploy.yml`. On every push to
`main` it runs:

1. `flyctl deploy` for the API app (release_command applies migrations).
2. `flyctl deploy` for the worker app.
3. Post-deploy `/health` smoke check (60s polling) — fails the workflow
   if the API never returns 200.
4. `amondnet/vercel-action` for the frontend (only after backend is up).

Required GitHub secrets:

| Secret | What to set |
| --- | --- |
| `FLY_API_TOKEN` | `flyctl auth token` |
| `FLY_APP_API` | `careeros-api` (or your app name) |
| `FLY_APP_WORKER` | `careeros-worker` |
| `API_HEALTH_URL` | `https://careeros-api.fly.dev/health` |
| `VERCEL_TOKEN` | From Vercel → Account → Tokens |
| `VERCEL_ORG_ID` | From Vercel → Settings → General |
| `VERCEL_PROJECT_ID` | From Vercel project → Settings → General |
| `GITLEAKS_LICENSE` | Optional (public repos work without it) |

## Post-deploy checklist

- [ ] `https://<vercel-domain>/` redirects to `/login` for unauthenticated users (middleware works)
- [ ] Google sign-in completes the OAuth round-trip and lands on `/dashboard`
- [ ] `GET https://careeros-api.fly.dev/health` returns 200
- [ ] `flyctl logs -a careeros-api | grep "Compiled successfully"` (or `Application startup complete`)
- [ ] `flyctl logs -a careeros-worker | grep "celery@"` — both worker + beat processes alive
- [ ] Settings → Account → Active devices lists at least your current session
- [ ] Cross-tenant probe: hit `/api/contacts/00000000-0000-0000-0000-000000000000` with your token → 404 (RLS hides it)

## Scaling beyond MVP

You stay free until any of:

- Supabase Postgres > 500 MB → upgrade to Pro ($25/mo)
- Supabase MAU > 50K → upgrade to Pro
- Upstash Redis > 10K commands/day → Pay-as-you-go (~$0.20 / 100K cmds)
- Fly.io concurrent users blow past one shared-CPU VM → add a second machine
  (`flyctl scale count 2`) or bump to `shared-cpu-2x`
- Sentry events > 5K/month → Team plan ($26/mo)

At ~1000 active users you're still under $50/month total infra spend.

## Rollback

`flyctl releases list -a careeros-api` shows the release history.
`flyctl releases rollback -a careeros-api` reverts to the previous
release. Migrations are not auto-reversed — keep schema changes
backward-compatible for one release so a rollback doesn't break the
older code reading the newer schema.
