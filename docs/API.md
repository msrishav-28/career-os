# API reference

> Live OpenAPI: `https://careeros-api.fly.dev/docs` (Swagger UI) and
> `https://careeros-api.fly.dev/openapi.json`. This document is the
> hand-written companion — it explains intent, auth model, and shapes
> that the OpenAPI dump alone doesn't capture.

## Auth model

Every endpoint except `/`, `/health`, and `/auth/callback` (frontend
route, not backend) requires a Supabase session.

- **Bearer token** in `Authorization: Bearer <jwt>` header
- **OR** Supabase SSR cookies (`sb-access-token`, or
  `sb-<project-ref>-auth-token` JSON-encoded format from
  `@supabase/ssr`)

The frontend's axios client reads the access token via
`supabase.auth.getSession()` and attaches it on every request; you
shouldn't need to touch this directly.

There is **no** `/auth/login` or `/auth/register` endpoint on the
backend. Authentication is delegated to Supabase — call
`supabase.auth.signInWithOAuth({provider:'google'})` or
`supabase.auth.signInWithPassword({email, password})` directly from
the frontend.

### Error responses

A global exception handler catches any uncaught exception and returns
a sanitized payload — no stack traces:

```json
{
  "detail": "Internal error",
  "request_id": "0d2e1c4a-...-..."
}
```

The `request_id` also appears in the `X-Request-ID` response header
and as a Sentry tag, so support tickets can be cross-referenced.

Intentional HTTP exceptions (404, 401, 403, 429) pass through with
their original `detail` and the same `request_id` envelope.

## Routes

### `/` and `/health`

| Method | Path | Auth | Returns |
| --- | --- | --- | --- |
| GET | `/` | none | `{"message", "version", "status"}` — liveness ping |
| GET | `/health` | none | `{"status", "environment", "checks": {db, redis}}` — DB + Redis pinged with 2s timeout each. Returns 200 even when degraded so load balancers don't yank healthy-ish instances. |

### Contacts — `/api/contacts/`

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/api/contacts/` | List the caller's contacts. Optional `status`, `contact_type`, `limit` (max 500). |
| POST | `/api/contacts/` | Create. Idempotency: `(user_id, source_url)` upserts when `source_url` provided. |
| GET | `/api/contacts/{id}` | Single contact. **404 if not owned by caller** (no info leak). |
| PUT | `/api/contacts/{id}` | Update. Same 404 semantics. |
| GET | `/api/contacts/pipeline/summary` | `Record<ContactStatus, int>` count by status. Single GROUP BY query. |

`Contact` shape — see `frontend/lib/schemas.ts::ContactSchema`. Key
fields: `name`, `email`, `linkedin_url`, `company`, `title`,
`contact_type` (career / researcher / beta_user / partnership / validation),
`status`, `quality_score (1-10)`, `tags[]`, `metadata` (JSONB).

### Messages — `/api/messages/`

| Method | Path | Notes |
| --- | --- | --- |
| POST | `/api/messages/generate` | `?contact_id=&context=` → returns 3 LLM-generated drafts via the outreach crew (Sonnet 4.7). Rate-limited 60/min. |
| GET | `/api/messages/pending` | Pending drafts for the approval UI. `?limit=5&offset=0`. |
| GET | `/api/messages/` | List with optional `status`, `contact_id`, `campaign_id`, `limit`. |
| POST | `/api/messages/` | Create a draft. |
| PUT | `/api/messages/{id}` | Update body/subject/metadata. |
| POST | `/api/messages/{id}/approve` | Mark approved. Optional `{ schedule, edits: { subject?, body? } }`. Fires `message.approved` webhook. |
| POST | `/api/messages/{id}/reject` | Optional `{ reason, feedback }`. |
| POST | `/api/messages/{id}/regenerate` | Re-runs the outreach crew. Rate-limited 30/min. |
| POST | `/api/messages/bulk-approve` | `{ message_ids: [...], schedule? }`. Only approves messages owned by the caller. |
| GET | `/api/messages/approval-queue` | Same as `?status=draft`. |

All single-id endpoints return 404 on cross-tenant attempts. The
bulk-approve count reflects only the rows the caller actually owned.

### Opportunities — `/api/opportunities/`

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/api/opportunities/` | List. Filters: `status`, `opportunity_type`, `min_match_score`, `limit`. |
| POST | `/api/opportunities/` | Manually create. |
| POST | `/api/opportunities/discover` | Trigger the discovery crew (Haiku tier). Rate-limited 30/min. |
| GET | `/api/opportunities/top` | Top-N by `match_score`. `?limit=10`. |
| PUT | `/api/opportunities/{id}` | Update. 404 cross-tenant. |

### Campaigns — `/api/campaigns/`

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/api/campaigns/` | List. Optional `?status=`. |
| POST | `/api/campaigns/` | Create. |
| PUT | `/api/campaigns/{id}` | Update. 404 cross-tenant. |
| GET | `/api/campaigns/{id}/metrics` | Aggregated metrics (sent / opened / replied / open rate / response rate / avg personalization). |

### Analytics — `/api/analytics/`

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/api/analytics/dashboard` | Top-of-dashboard summary. `?days=7`. See `DashboardSummary` in schemas. |
| GET | `/api/analytics/outreach` | Outreach metrics window. `?days=30`. |
| GET | `/api/analytics/pipeline` | Pipeline funnel + conversion. |
| GET | `/api/analytics/campaigns` | Per-campaign performance. |
| GET | `/api/analytics/skill-gaps` | Gap detection vs target roles. |
| GET | `/api/analytics/network-health` | Network composition score. |
| GET | `/api/analytics/goal-progress` | Progress against onboarding goals. |
| GET | `/api/analytics/insights` | AI-generated insights. `?limit=10`. |
| POST | `/api/analytics/weekly-report/generate` | Kicks the weekly-report Celery task. |

### Onboarding — `/api/onboarding/`

| Method | Path | Notes |
| --- | --- | --- |
| POST | `/api/onboarding/resume` | Multipart upload (`file=...`, PDF/DOCX/TXT, ≤10MB). Returns `{ upload_id, status }`. |
| GET | `/api/onboarding/resume/{upload_id}/status` | `{ status: processing\|complete\|failed, extracted_data }`. Caller must own the upload. |
| POST | `/api/onboarding/objectives` | Saves target roles/companies/locations/exclusions to `profiles.settings`. |
| POST | `/api/onboarding/simulate` | Returns a preview of estimated matches. |

### Profile — `/api/profile/`

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/api/profile/` | Caller's row from `profiles`. Returns an empty shell for new users instead of 404. |
| POST | `/api/profile/store` | Write profile chunks to the vector store + persist to `profiles.profile_data`. |
| PUT | `/api/profile/settings` | Upsert into `profiles.settings`. |
| GET | `/api/profile/query` | Vector-search the caller's profile. `?query=&n_results=` (clamped 1-50). |

### System — `/api/system/`

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/api/system/status` | Per-user system status + health badges. |
| POST | `/api/system/pause` | Pauses **only this user's** automation (per-user Redis key). |
| POST | `/api/system/resume` | Resumes. |

### Account / multi-device sessions — `/api/account/`

All these are Phase-3 / Phase-4 additions.

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/api/account/sessions` | Caller's active Supabase sessions. Each has `id`, `user_agent`, `ip`, `created_at`, `refreshed_at`, `current` flag. |
| DELETE | `/api/account/sessions/{id}` | Revoke one session. 404 if not owned by caller. |
| DELETE | `/api/account/sessions` | Revoke every session **except the current** one. Returns `{ revoked: int }`. |
| GET | `/api/account/usage` | Today / 7d / 30d LLM spend + budget cap / remaining. Backs the spend widget. |

### Tasks — `/api/tasks/`

Background-task triggers.

| Method | Path | Notes |
| --- | --- | --- |
| POST | `/api/tasks/outreach/generate-async` | Kicks `generate_outreach_async` Celery task. |
| POST | `/api/tasks/outreach/batch-generate` | Batch variant. |
| POST | `/api/tasks/opportunities/discover-async` | Async discovery. |
| POST | `/api/tasks/followup/auto-generate` | Auto follow-up generation. |
| GET | `/api/tasks/task/{task_id}` | Poll task status. **Auth required** (Phase-1 fix). |
| POST | `/api/tasks/scheduled/trigger/{task_name}` | **Admin only.** Manually run a periodic task. |
| GET | `/api/tasks/scheduled/status` | **Admin only.** Lists the Celery-beat schedule. |

### Webhooks — `/api/webhooks/`

| Method | Path | Notes |
| --- | --- | --- |
| POST | `/api/webhooks/` | Register a webhook for `message.approved`, `message.sent`, `contact.created`, etc. Returns a signing `secret`. |
| GET | `/api/webhooks/` | List the caller's webhooks. |
| DELETE | `/api/webhooks/{id}` | Remove. |
| POST | `/api/webhooks/{id}/test` | Send a test event. |

Outgoing webhooks are HMAC-signed with the per-webhook secret and the
`X-CareerOS-Signature` header.

### Feature flags — `/api/feature-flags/`

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/api/feature-flags/` | All flag states for the caller. |
| GET | `/api/feature-flags/{name}` | One flag's state for the caller. |

### Admin — `/admin/`

Admin-only (caller's email must be in `ADMIN_EMAILS`).

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/admin/feature-flags` | Full flag config. |
| POST | `/admin/feature-flags/enable` | Set rollout percentage. |
| POST | `/admin/feature-flags/disable` | Force-off. |
| POST | `/admin/feature-flags/override` | Per-user flag override. |
| POST | `/admin/sync-vectordb` | Trigger the pgvector reconciliation job. |

## Rate limits

| Endpoint | Limit |
| --- | --- |
| `POST /api/messages/generate` | 60 / min / user |
| `POST /api/messages/{id}/regenerate` | 30 / min / user |
| `POST /api/opportunities/discover` | 30 / min / user |

Exceeding the limit returns 429 with `Retry-After` and
`X-RateLimit-Limit` headers. If Redis is briefly unreachable the
limiter fails **soft** (allows + logs to Sentry); a sustained outage
>60s flips to fail-closed (503).

## Per-user LLM budget

Every LLM-calling endpoint runs a pre-flight check against the
caller's daily budget (default $0.50/user/day). If the call would
exceed the cap, the route returns 429 with the time until midnight
UTC. Override per-user via the Redis hash `llm_budget_overrides`
(no UI yet — support tool).

## TypeScript types

The frontend's `lib/schemas.ts` defines a zod schema for every
shape on this page. Import `Contact`, `Message`, `Opportunity`,
`Campaign`, `DashboardSummary`, `SessionInfo`, etc. directly — they
mirror the Pydantic models on the backend so frontend and backend
can't drift in opposite directions.
