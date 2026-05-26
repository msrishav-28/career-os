"""
Alembic env for CareerOS.

- Reads the connection string from ``settings.DATABASE_URL`` so the same
  source of truth governs both runtime sessions and migrations.
- Uses synchronous psycopg2-style URL for Alembic (asyncpg is great at
  runtime but Alembic's online migration path is synchronous).
- We don't declare SQLAlchemy ORM models — migrations are written by
  hand in raw SQL. Autogeneration would be misleading.
"""
from __future__ import annotations

import os
import sys
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

# Make `config`, `db`, etc. importable when alembic is invoked from
# backend/.
HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND_ROOT = os.path.abspath(os.path.join(HERE, os.pardir))
if BACKEND_ROOT not in sys.path:
    sys.path.insert(0, BACKEND_ROOT)

from config.settings import settings  # noqa: E402

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)


def _sync_db_url() -> str:
    """
    Alembic needs a synchronous Postgres driver. Convert our runtime
    DATABASE_URL (which uses asyncpg or postgres scheme) into a
    psycopg2-style URL.
    """
    raw = settings.DATABASE_URL or "postgresql://postgres:postgres@localhost:5432/careeros"
    if raw.startswith("postgresql+asyncpg://"):
        return raw.replace("postgresql+asyncpg://", "postgresql://", 1)
    if raw.startswith("postgres://"):
        return raw.replace("postgres://", "postgresql://", 1)
    return raw


# Inject into the alembic config so engine_from_config picks it up.
config.set_main_option("sqlalchemy.url", _sync_db_url())


# Migrations are written manually — no ORM metadata to autogenerate against.
target_metadata = None


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode (emits SQL to stdout)."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode against a live connection."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
