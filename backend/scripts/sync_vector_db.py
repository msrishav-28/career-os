"""
Sync vector embeddings from PostgreSQL.

Phase-2 rewrite: the legacy script referenced ``chroma_service.network_collection``,
which is gone — embeddings now live in the single ``vector_embeddings``
table (see Alembic migration 0003). The job is still useful for two
reasons:

1. Catch drift between the ``contacts`` table and ``vector_embeddings``
   (a contact deleted while a worker was mid-flight may leave an
   orphan row, and vice versa).
2. Backfill embeddings for contacts whose vector representation was
   never written.

Usage::

    python scripts/sync_vector_db.py
"""
import asyncio
import logging
import os
import sys

# Make `db`, `services`, etc. importable when invoked from anywhere.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


async def sync_vector_db() -> None:
    """Reconcile vector_embeddings against the contacts table per user."""
    from db.session import get_sessionmaker
    from services.sync_service import sync_service
    from services.vector_service import vector_service

    sessionmaker = get_sessionmaker()

    async with sessionmaker() as session:
        users_result = await session.execute(text("SELECT id FROM users"))
        users = [str(row["id"]) for row in users_result.mappings().all()]
        logger.info("Found %d user(s) to sync", len(users))

        for user_id in users:
            logger.info("Syncing user %s...", user_id)

            # Drift detection lives in sync_service so the contract stays
            # one place. It already returns orphaned/missing id lists.
            try:
                drift = await sync_service.detect_drift(session, user_id)
            except Exception as e:
                logger.warning("drift detection failed for %s (%s); skipping", user_id, e)
                continue

            logger.info("  Postgres contacts: %s", drift.get("postgres_count", 0))
            logger.info("  Vector DB contacts: %s", drift.get("vector_db_count", 0))

            for cid in drift.get("orphaned_in_vector_db", []):
                try:
                    rows = vector_service.query_documents(
                        user_id,
                        "network_knowledge",
                        query_text="",
                        n_results=100,
                        where={"contact_id": cid},
                    )
                    ids = [r["id"] for r in rows if r.get("id")]
                    if ids:
                        deleted = vector_service.delete_documents(user_id, ids)
                        logger.info("  Cleaned %d orphan row(s) for contact %s", deleted, cid)
                except Exception as e:
                    logger.warning("  Failed to clean orphan %s: %s", cid, e)

            for cid in drift.get("missing_in_vector_db", []):
                try:
                    from uuid import UUID

                    from db import contacts_repo

                    contact = await contacts_repo.get(session, UUID(cid), UUID(user_id))
                    if contact:
                        await sync_service.sync_contact_create(session, UUID(user_id), contact)
                        logger.info("  Re-synced contact: %s", cid)
                except Exception as e:
                    logger.warning("  Failed to re-sync %s: %s", cid, e)

            if drift.get("in_sync"):
                logger.info("  ✓ User %s is in sync", user_id)

    logger.info("Sync complete!")


if __name__ == "__main__":
    asyncio.run(sync_vector_db())
