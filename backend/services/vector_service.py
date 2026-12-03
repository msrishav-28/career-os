"""
Vector store service — direct pgvector + OpenAI embeddings.

Phase-2 rewrite: dropped the ``langchain_community.vectorstores.pgvector``
wrapper and ``langchain_openai`` embeddings. This module now talks
directly to:

* Postgres via a small sync ``psycopg2`` connection pool — the service
  is invoked from sync contexts (routes via FastAPI sync handlers,
  Celery tasks, scheduled jobs)
* OpenAI via the official SDK for ``text-embedding-3-small``

Single table ``vector_embeddings`` holds everything; rows are grouped
by ``(user_id, collection)`` and RLS ensures cross-tenant isolation
at the database layer.

Public API kept stable on purpose so callers don't change:

    vector_service.store_user_profile(user_id, profile_data)
    vector_service.query_user_profile(user_id, query, n_results)
    vector_service.store_successful_template(...)
    vector_service.get_similar_templates(...)
    vector_service.store_network_insight(...)
    vector_service.query_network_knowledge(...)
    vector_service.add_documents(...)
    vector_service.query_documents(...)
    vector_service.delete_documents(...)
"""
from __future__ import annotations

import json
import logging
import uuid
from typing import Any, Dict, List, Optional

import psycopg2
from psycopg2.extras import RealDictCursor

from config.settings import settings


logger = logging.getLogger("careeros.vector")


EMBED_MODEL = "text-embedding-3-small"
EMBED_DIMS = 1536


# ---------------------------------------------------------------------------
# OpenAI client (lazy — don't crash on import when key isn't set)
# ---------------------------------------------------------------------------
_openai_client = None


def _get_openai_client():
    global _openai_client
    if _openai_client is None:
        # Imported lazily so unit tests that don't touch embeddings
        # don't have to install/configure openai.
        from openai import OpenAI

        if not settings.OPENAI_API_KEY:
            raise ValueError("Set your own OPENAI_API_KEY for cloud embeddings")
        _openai_client = OpenAI(api_key=settings.OPENAI_API_KEY)
    return _openai_client


def _embed_one(text: str) -> List[float]:
    """Synchronous single-text embedding via OpenAI."""
    client = _get_openai_client()
    resp = client.embeddings.create(model=EMBED_MODEL, input=text)
    return resp.data[0].embedding


def _embed_many(texts: List[str]) -> List[List[float]]:
    """Synchronous batched embedding."""
    if not texts:
        return []
    client = _get_openai_client()
    resp = client.embeddings.create(model=EMBED_MODEL, input=texts)
    # OpenAI returns items in input order
    return [d.embedding for d in resp.data]


# ---------------------------------------------------------------------------
# Postgres connection (sync, lazy)
# ---------------------------------------------------------------------------
def _sync_db_url() -> str:
    """Normalize DATABASE_URL to a sync psycopg2 URL."""
    raw = settings.DATABASE_URL or ""
    if not raw:
        return "postgresql://postgres:postgres@localhost:5432/careeros"
    if raw.startswith("postgresql+asyncpg://"):
        return raw.replace("postgresql+asyncpg://", "postgresql://", 1)
    if raw.startswith("postgres://"):
        return raw.replace("postgres://", "postgresql://", 1)
    return raw


def _connect():
    """Return a fresh psycopg2 connection. Callers close it (or use ``with``).

    A real production setup would use a pool (``psycopg2.pool``) but
    embeddings traffic is low-frequency compared to the asyncpg-backed
    request path, so a per-call connection keeps the surface tiny.
    """
    return psycopg2.connect(_sync_db_url())


def _vector_literal(vec: List[float]) -> str:
    """pgvector accepts a string literal like '[0.1,0.2,...]'."""
    return "[" + ",".join(f"{v:.7f}" for v in vec) + "]"


# ---------------------------------------------------------------------------
# Generic document CRUD (sub-stores live in the ``collection`` column)
# ---------------------------------------------------------------------------
class VectorDBService:
    """Sync service for storing and querying embeddings in pgvector."""

    # -- Generic CRUD ------------------------------------------------------
    def add_documents(
        self,
        user_id: str,
        collection: str,
        documents: List[str],
        metadatas: Optional[List[Dict[str, Any]]] = None,
        ids: Optional[List[str]] = None,
    ) -> List[str]:
        """Insert documents + their embeddings. Returns the row ids."""
        if not documents:
            return []
        metadatas = metadatas or [{} for _ in documents]
        if len(metadatas) != len(documents):
            raise ValueError("documents and metadatas must be the same length")
        ids = ids or [str(uuid.uuid4()) for _ in documents]

        try:
            vectors = _embed_many(documents)
        except Exception as e:
            logger.warning("OpenAI embedding failed (%s); skipping insert", e)
            return []

        with _connect() as conn:
            with conn.cursor() as cur:
                for doc_id, doc, meta, vec in zip(ids, documents, metadatas, vectors):
                    cur.execute(
                        """
                        INSERT INTO vector_embeddings
                            (id, user_id, collection, content, metadata, embedding)
                        VALUES (%s, %s, %s, %s, %s::jsonb, %s::vector)
                        ON CONFLICT (id) DO UPDATE
                          SET content = EXCLUDED.content,
                              metadata = EXCLUDED.metadata,
                              embedding = EXCLUDED.embedding
                        """,
                        (
                            doc_id,
                            user_id,
                            collection,
                            doc,
                            json.dumps(meta),
                            _vector_literal(vec),
                        ),
                    )
            conn.commit()
        return ids

    def query_documents(
        self,
        user_id: str,
        collection: str,
        query_text: str,
        n_results: int = 5,
        where: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Cosine-similarity search inside (user_id, collection).

        Returns a list of dicts, each with ``id``, ``content``, ``text``,
        ``metadata``, ``distance``. Both ``content`` and ``text`` are
        provided so callers that read either key work without changing.
        """
        try:
            qvec = _embed_one(query_text)
        except Exception as e:
            logger.warning("OpenAI embedding failed (%s); returning []", e)
            return []

        # Optional metadata filter (simple equality on top-level keys only).
        # More complex filters can be added later if needed.
        where_clauses = ["user_id = %s", "collection = %s"]
        params: List[Any] = [user_id, collection]
        if where:
            for key, val in where.items():
                where_clauses.append("metadata ->> %s = %s")
                params.extend([key, str(val)])
        params.extend([_vector_literal(qvec), n_results])

        sql = f"""
            SELECT id::text, content, metadata,
                   embedding <=> %s::vector AS distance
              FROM vector_embeddings
             WHERE {' AND '.join(where_clauses)}
             ORDER BY distance ASC
             LIMIT %s
        """  # noqa: S608 — clauses are static identifiers, values parameterized

        # The vector literal placeholder needs to land in ORDER BY, so we
        # reshuffle params: the SELECT distance also wants the same vec.
        # Easier path: bind the vector once via two placeholders.
        sql = f"""
            SELECT id::text, content, metadata,
                   embedding <=> %s::vector AS distance
              FROM vector_embeddings
             WHERE {' AND '.join(where_clauses)}
             ORDER BY embedding <=> %s::vector ASC
             LIMIT %s
        """  # noqa: S608

        # Rebuild params in the correct order: select-distance vec, filters,
        # order-by vec, limit.
        sql_params: List[Any] = [_vector_literal(qvec), user_id, collection]
        if where:
            for key, val in where.items():
                sql_params.extend([key, str(val)])
        sql_params.extend([_vector_literal(qvec), n_results])

        with _connect() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(sql, sql_params)
                rows = cur.fetchall()

        return [
            {
                "id": row["id"],
                "content": row["content"],
                # Some callers (the new crews) read ``text``; keep both.
                "text": row["content"],
                "metadata": row["metadata"] or {},
                "distance": float(row["distance"]) if row["distance"] is not None else None,
            }
            for row in rows
        ]

    def update_document(
        self,
        user_id: str,
        document_id: str,
        document: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Update a single document. Re-embeds if ``document`` is provided."""
        if document is None and metadata is None:
            return
        if document is not None:
            try:
                vec = _embed_one(document)
            except Exception as e:
                logger.warning("re-embedding failed (%s)", e)
                return
            with _connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE vector_embeddings
                           SET content = %s,
                               metadata = COALESCE(%s::jsonb, metadata),
                               embedding = %s::vector
                         WHERE id = %s AND user_id = %s
                        """,
                        (
                            document,
                            json.dumps(metadata) if metadata is not None else None,
                            _vector_literal(vec),
                            document_id,
                            user_id,
                        ),
                    )
                conn.commit()
        else:
            with _connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE vector_embeddings
                           SET metadata = %s::jsonb
                         WHERE id = %s AND user_id = %s
                        """,
                        (json.dumps(metadata or {}), document_id, user_id),
                    )
                conn.commit()

    def delete_documents(self, user_id: str, ids: List[str]) -> int:
        """Delete by id, scoped to ``user_id``. Returns rows deleted."""
        if not ids:
            return 0
        with _connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM vector_embeddings "
                    "WHERE id = ANY(%s) AND user_id = %s",
                    (ids, user_id),
                )
                deleted = cur.rowcount
            conn.commit()
        return deleted or 0

    def get_collection_count(self, user_id: str, collection: str) -> int:
        with _connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT COUNT(*) FROM vector_embeddings "
                    "WHERE user_id = %s AND collection = %s",
                    (user_id, collection),
                )
                row = cur.fetchone()
        return int(row[0]) if row else 0

    # -- User profile sub-store -------------------------------------------
    def store_user_profile(self, user_id: str, profile_data: Dict[str, Any]) -> None:
        """Replace the user's profile chunks with a fresh set."""
        documents: List[str] = []
        metadatas: List[Dict[str, Any]] = []

        if profile_data.get("skills"):
            documents.append(f"User skills: {', '.join(profile_data['skills'])}")
            metadatas.append({"type": "skills", "category": "technical",
                              "skills": profile_data["skills"]})

        for project in profile_data.get("projects", []) or []:
            documents.append(
                f"Project: {project.get('name', '')}. "
                f"{project.get('description', '')}. "
                f"Tech: {project.get('tech_stack', '')}"
            )
            metadatas.append({
                "type": "project",
                "name": project.get("name", ""),
                "url": project.get("url", ""),
            })

        for exp in profile_data.get("experiences", []) or []:
            documents.append(
                f"Experience: {exp.get('title', '')} at {exp.get('company', '')}. "
                f"{exp.get('description', '')}"
            )
            metadatas.append({
                "type": "experience",
                "company": exp.get("company", ""),
                "title": exp.get("title", ""),
            })

        for goal in profile_data.get("goals", []) or []:
            documents.append(
                f"Career goal: {goal.get('goal', '')}. "
                f"Priority: {goal.get('priority', 'medium')}"
            )
            metadatas.append({
                "type": "goal",
                "priority": goal.get("priority", "medium"),
                "deadline": goal.get("deadline", ""),
            })

        # Clear the existing user_profile rows and re-write. Two queries
        # keep the API simple; the embeddings cost dominates anyway.
        with _connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM vector_embeddings "
                    "WHERE user_id = %s AND collection = %s",
                    (user_id, "user_profile"),
                )
            conn.commit()

        if documents:
            self.add_documents(user_id, "user_profile", documents, metadatas)

    def query_user_profile(
        self, user_id: str, query: str, n_results: int = 5
    ) -> List[Dict[str, Any]]:
        try:
            return self.query_documents(user_id, "user_profile", query, n_results)
        except Exception as e:
            logger.warning("query_user_profile failed (%s)", e)
            return []

    # -- Outreach template sub-store --------------------------------------
    def store_successful_template(
        self,
        user_id: str,
        message: str,
        response_rate: float,
        template_type: str,
        persona: str,
    ) -> None:
        meta = {
            "response_rate": response_rate,
            "template_type": template_type,
            "persona": persona,
            "success": True,
        }
        self.add_documents(user_id, "outreach_templates", [message], [meta])

    def get_similar_templates(
        self,
        user_id: str,
        context: str,
        persona: str,
        n_results: int = 3,
    ) -> List[Dict[str, Any]]:
        try:
            rows = self.query_documents(
                user_id, "outreach_templates", context, n_results,
                where={"persona": persona},
            )
            return [{"template": r["content"], "metadata": r["metadata"]} for r in rows]
        except Exception as e:
            logger.warning("get_similar_templates failed (%s)", e)
            return []

    # -- Network knowledge sub-store --------------------------------------
    def store_network_insight(
        self, user_id: str, insight: str, metadata: Dict[str, Any]
    ) -> None:
        self.add_documents(user_id, "network_knowledge", [insight], [metadata])

    def query_network_knowledge(
        self, user_id: str, query: str, n_results: int = 5
    ) -> List[Dict[str, Any]]:
        try:
            rows = self.query_documents(user_id, "network_knowledge", query, n_results)
            return [{"insight": r["content"], "metadata": r["metadata"]} for r in rows]
        except Exception as e:
            logger.warning("query_network_knowledge failed (%s)", e)
            return []


# Singleton — same import shape as before.
vector_service = VectorDBService()
