# syntax=docker/dockerfile:1.7
#
# CareerOS backend image — FastAPI + Celery worker + Alembic.
#
# Same image is reused as backend, celery-worker, and celery-beat in
# docker-compose.yml and as backend + worker in fly.toml — the CMD is
# overridden per service. The default CMD starts uvicorn; docker-compose
# wraps that with `alembic upgrade head` so schema migrations run on
# every backend boot.
FROM python:3.11-slim

WORKDIR /app

# System deps:
#   - build-essential / gcc:  some pip wheels (pgvector, asyncpg) compile C extensions
#   - libpq-dev:              psycopg2 build needs Postgres headers
#   - curl:                   used by the HEALTHCHECK below
#   - postgresql-client:      handy for `psql` inside the container
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
        build-essential \
        gcc \
        libpq-dev \
        curl \
        postgresql-client \
 && rm -rf /var/lib/apt/lists/*

# Install Python deps first so the layer caches independently of source.
COPY requirements.txt .
ARG LOCAL_SEMANTIC=false
RUN pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir -r requirements.txt \
 && if [ "$LOCAL_SEMANTIC" = true ]; then pip install --no-cache-dir "sentence-transformers>=3.2,<6"; fi

# Application code.
COPY . .

# Don't write .pyc files inside the container; flush stdout/stderr so
# logs show up promptly in `docker logs` and Fly's log shipper.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD curl -fsS http://localhost:8000/health || exit 1

CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
