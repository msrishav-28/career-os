"""
FastAPI application entry point.

Adds the following Phase-1 hardening on top of the existing route mounts:

* Global exception handler — every uncaught exception becomes a
  sanitized ``{"detail": "Internal error", "request_id": "..."}``
  response. Full traceback goes to logs + Sentry. Previously each route
  hand-rolled ``except Exception as e: HTTPException(500, str(e))``
  which leaked stack traces, DB error strings, and OpenAI error
  messages to clients.
* CORS — wildcard origins removed in dev unless explicitly opted in.
  Local dev defaults to ``http://localhost:3000``. Production refuses
  to start with no ``ALLOWED_ORIGINS`` set (enforced in settings).
* Health check — DB ping and Redis ping wrapped in
  ``asyncio.wait_for`` with a 2-second budget each. Previously a slow
  Redis connection could hang the endpoint indefinitely.
* Request-ID middleware — every request gets a UUID that surfaces in
  the response header and any exception payload, so support tickets
  can be cross-referenced against Sentry events.
"""
from fastapi import FastAPI, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import BaseHTTPMiddleware
import asyncio
import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from config.settings import settings
from db.session import open_db_session
from services import redis_service

# Sentry is optional — if the package isn't installed, the rest of the
# app still works. This matters for lightweight test environments and
# CI runs where we don't want to require sentry-sdk just to import.
try:
    import sentry_sdk  # type: ignore[import-not-found]
except ImportError:
    sentry_sdk = None  # type: ignore[assignment]

# ---------------------------------------------------------------------------
# Logging — basic config so structured logs go somewhere useful in dev.
# Production should configure JSON output via uvicorn / fly.io log shipping.
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("careeros.api")


# ---------------------------------------------------------------------------
# Sentry
# ---------------------------------------------------------------------------
# Phase-4 hardening: events are scrubbed before send so we never ship
# Authorization headers, cookies, JWTs, or auth/account request bodies
# to Sentry. send_default_pii=False already disables Sentry's own PII
# auto-capture; before_send catches everything that flows in via
# capture_exception/capture_message paths.
_SENSITIVE_HEADER_NAMES = {
    "authorization",
    "cookie",
    "set-cookie",
    "x-csrf-token",
    "x-supabase-auth",
}
_SENSITIVE_PATH_PREFIXES = (
    "/auth/",
    "/api/network/",
    "/api/account/sessions",
    "/api/profile/store",
    "/api/onboarding/resume",
)


def _scrub_event(event, _hint):
    """Sentry before_send hook — remove sensitive request data."""
    request = (event or {}).get("request") or {}
    # Scrub headers
    headers = request.get("headers")
    if isinstance(headers, dict):
        for name in list(headers.keys()):
            if name.lower() in _SENSITIVE_HEADER_NAMES:
                headers[name] = "[scrubbed]"
    # Scrub query strings (they're URL-visible and may carry tokens)
    if "query_string" in request:
        request["query_string"] = ""
    # Drop bodies for auth/account/sensitive paths
    url = request.get("url", "")
    if any(url and prefix in url for prefix in _SENSITIVE_PATH_PREFIXES):
        request.pop("data", None)
        request.pop("json", None)
    # Drop ``user.ip_address`` — we don't need IPs in error reports
    user = (event or {}).get("user") or {}
    user.pop("ip_address", None)
    return event


if settings.SENTRY_DSN and sentry_sdk is not None:
    sentry_sdk.init(
        dsn=settings.SENTRY_DSN,
        environment=settings.ENVIRONMENT,
        release=settings.SENTRY_RELEASE,
        # Sentry's own auto-PII capture is OFF.
        send_default_pii=False,
        # Anything we explicitly capture goes through this hook too.
        before_send=_scrub_event,
        # Don't capture local breadcrumb logs above WARNING from our own
        # rate-limit / DB layers (they're already in app logs).
        max_breadcrumbs=50,
    )


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------
app = FastAPI(
    title="CareerOS API",
    description="Personal career CRM and local network recommendations",
    version="1.0.0",
)


# ---------------------------------------------------------------------------
# Request-ID middleware
# ---------------------------------------------------------------------------
class RequestIDMiddleware(BaseHTTPMiddleware):
    """Stamps a unique request id on every request/response."""

    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response


app.add_middleware(RequestIDMiddleware)


# ---------------------------------------------------------------------------
# CORS
# ---------------------------------------------------------------------------
def _resolve_cors_origins() -> list[str]:
    """
    Resolve the CORS allowed-origin list.

    - Production: settings validator already required ALLOWED_ORIGINS to
      be non-empty, so we just parse it.
    - Non-production: parse ALLOWED_ORIGINS if set, else fall back to
      localhost:3000 (the Next.js dev server). We deliberately do NOT
      default to ``["*"]`` because we ``allow_credentials=True`` and
      browsers reject the wildcard+credentials combination anyway.
    """
    raw = (settings.ALLOWED_ORIGINS or "").strip()
    if raw:
        return [o.strip() for o in raw.split(",") if o.strip()]
    if settings.is_production:
        # Should never reach here because the validator throws first,
        # but be defensive.
        return []
    return ["http://localhost:3000"]


app.add_middleware(
    CORSMiddleware,
    allow_origins=_resolve_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],
)


# ---------------------------------------------------------------------------
# Global exception handlers
# ---------------------------------------------------------------------------
@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    """
    Pass through intentional HTTP exceptions (404, 401, 403, etc).

    We still attach the request id so support can cross-reference, but
    we do NOT scrub the detail because route handlers raise these with
    user-safe messages.
    """
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "detail": exc.detail,
            "request_id": getattr(request.state, "request_id", None),
        },
        headers={"X-Request-ID": getattr(request.state, "request_id", "")},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    """
    Catch-all for unexpected errors.

    Returns a sanitized payload so we don't leak stack traces, DB
    error strings, or LLM provider error details to clients. Full
    context goes to logs + Sentry, indexed by request id.
    """
    request_id = getattr(request.state, "request_id", None) or str(uuid.uuid4())
    logger.exception(
        "Unhandled exception",
        extra={
            "request_id": request_id,
            "path": request.url.path,
            "method": request.method,
        },
    )
    # Sentry captures via the exception hook automatically when configured,
    # but tag it with request id explicitly so the breadcrumb links up.
    if settings.SENTRY_DSN and sentry_sdk is not None:
        with sentry_sdk.push_scope() as scope:
            scope.set_tag("request_id", request_id)
            scope.set_context(
                "request",
                {"method": request.method, "path": request.url.path},
            )
            sentry_sdk.capture_exception(exc)

    return JSONResponse(
        status_code=500,
        content={"detail": "Internal error", "request_id": request_id},
        headers={"X-Request-ID": request_id},
    )


# ---------------------------------------------------------------------------
# Routers
# ---------------------------------------------------------------------------
from api.routes import contacts, campaigns, messages, opportunities, profile, analytics, tasks  # noqa: E402
from api.routes import network, system, onboarding, webhooks, feature_flags, admin, account  # noqa: E402

# /auth/* endpoints used to mount a custom-JWT login/register router.
# That code is gone — Supabase Auth owns identity now and the frontend
# talks to ``supabase.auth.signInWith*`` directly. Calls to the old
# paths return 404, which is the correct signal.
app.include_router(network.router, prefix="/api/network", tags=["network"])
app.include_router(profile.router, prefix="/api/profile", tags=["profile"])
app.include_router(contacts.router, prefix="/api/contacts", tags=["contacts"])
app.include_router(campaigns.router, prefix="/api/campaigns", tags=["campaigns"])
app.include_router(messages.router, prefix="/api/messages", tags=["messages"])
app.include_router(opportunities.router, prefix="/api/opportunities", tags=["opportunities"])
app.include_router(analytics.router, prefix="/api/analytics", tags=["analytics"])
app.include_router(tasks.router, prefix="/api/tasks", tags=["tasks"])
app.include_router(system.router, prefix="/api/system", tags=["system"])
app.include_router(onboarding.router, prefix="/api/onboarding", tags=["onboarding"])
app.include_router(webhooks.router, prefix="/api/webhooks", tags=["webhooks"])
app.include_router(feature_flags.router, prefix="/api/feature-flags", tags=["feature-flags"])
app.include_router(account.router, prefix="/api/account", tags=["account"])
app.include_router(admin.router, prefix="/admin", tags=["admin"])


# ---------------------------------------------------------------------------
# Root + health
# ---------------------------------------------------------------------------
@app.get("/")
async def root():
    return {
        "message": "CareerOS API",
        "version": "1.0.0",
        "status": "running",
    }


# Health-check budget per dependency. Keep small — the endpoint should
# answer quickly even when something is wrong.
_HEALTH_TIMEOUT_S = 2.0


async def _check_db(session: AsyncSession) -> bool:
    try:
        await asyncio.wait_for(session.execute(text("SELECT 1")), timeout=_HEALTH_TIMEOUT_S)
        return True
    except (asyncio.TimeoutError, Exception):  # noqa: BLE001
        return False


async def _check_redis() -> bool:
    try:
        # redis-py's ping is blocking; run it in a thread + cap with wait_for.
        await asyncio.wait_for(
            asyncio.to_thread(redis_service.client.ping),
            timeout=_HEALTH_TIMEOUT_S,
        )
        return True
    except (asyncio.TimeoutError, Exception):  # noqa: BLE001
        return False


@app.get("/health")
async def health_check(session: AsyncSession = Depends(open_db_session)):
    """Health check (DB + Redis) with per-dependency timeouts."""
    db_ok, redis_ok = await asyncio.gather(_check_db(session), _check_redis())
    status_str = "healthy" if db_ok and redis_ok else "degraded"
    # Return 200 even when degraded so a load balancer with a strict
    # health check doesn't yank us out of rotation for transient Redis
    # blips. Use the JSON payload to drive alerting.
    return {
        "status": status_str,
        "environment": settings.ENVIRONMENT,
        "checks": {"db": db_ok, "redis": redis_ok},
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
