"""Chroma/Gemini knowledge-base store for similar resolved tickets."""

from __future__ import annotations

import contextlib
import hashlib
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.ai.pii import mask_pii
from app.config import settings
from app.exceptions import KnowledgeBaseUnavailableError
from app.kb.schemas import KbReindexResponse, SimilarTicketMatch, SimilarTicketsResponse
from app.models import Comment, Ticket, User
from app.schemas import TicketCategory, TicketStatus, UserRole

logger = logging.getLogger(__name__)

ELIGIBLE_STATUSES = {TicketStatus.RESOLVED.value, TicketStatus.CLOSED.value}
KB_ID_PREFIX = "kb-ticket-"
SNIPPET_MAX = 500
RESOLUTION_MAX = 2000
DOC_MAX = 4000


class EmbeddingProvider(Protocol):
    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...


class GeminiEmbeddingProvider:
    """google-genai embedding provider (sync client)."""

    def __init__(self) -> None:
        key = settings.gemini_api_key
        if key is None or not key.get_secret_value().strip():
            raise KnowledgeBaseUnavailableError()
        from google import genai  # type: ignore
        from google.genai import types  # type: ignore

        http_options = None
        try:
            http_options = types.HttpOptions(timeout=8000)
        except (AttributeError, TypeError, ValueError):
            http_options = None
        kwargs: dict[str, Any] = {"api_key": key.get_secret_value().strip()}
        if http_options is not None:
            kwargs["http_options"] = http_options
        self._client = genai.Client(**kwargs)
        self._types = types
        self._model = settings.gemini_embedding_model
        self._dims = settings.gemini_embedding_dimensions

    def _embed(self, texts: list[str], task_type: str) -> list[list[float]]:
        if not texts:
            return []
        try:
            config = self._types.EmbedContentConfig(
                task_type=task_type,
                output_dimensionality=self._dims,
            )
            resp = self._client.models.embed_content(
                model=self._model,
                contents=texts,
                config=config,
            )
            embeddings = getattr(resp, "embeddings", None) or []
            out: list[list[float]] = []
            for emb in embeddings:
                values = list(getattr(emb, "values", None) or [])
                if not values:
                    raise ValueError("empty embedding")
                out.append([float(v) for v in values])
            if len(out) != len(texts):
                raise ValueError("embedding count mismatch")
            return out
        except KnowledgeBaseUnavailableError:
            raise
        except Exception as exc:
            logger.warning("KB embedding failed: %s", type(exc).__name__)
            raise KnowledgeBaseUnavailableError() from exc

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._embed(texts, "RETRIEVAL_DOCUMENT")

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text], "RETRIEVAL_QUERY")[0]


@dataclass
class KBEntry:
    ticket_id: int
    title: str
    category: str
    status: str
    document: str
    resolution_snippet: str
    content_hash: str
    indexed_at: str


def _kb_id(ticket_id: int) -> str:
    return f"{KB_ID_PREFIX}{ticket_id}"


def _ticket_id_from_kb_id(kb_id: str) -> int | None:
    if not kb_id.startswith(KB_ID_PREFIX):
        return None
    raw = kb_id.removeprefix(KB_ID_PREFIX)
    return int(raw) if raw.isdigit() else None


def _truncate(text: str, limit: int) -> str:
    clean = " ".join(text.split())
    if len(clean) <= limit:
        return clean
    return clean[: max(0, limit - 1)].rstrip() + "…"


def _resolution_text(ticket: Ticket, agent_comments: list[Comment]) -> str:
    if agent_comments:
        joined = "\n".join(c.body.strip() for c in agent_comments if c.body and c.body.strip())
        if joined.strip():
            return joined.strip()[:RESOLUTION_MAX]
    if ticket.suggested_reply and ticket.suggested_reply.strip():
        return ticket.suggested_reply.strip()[:RESOLUTION_MAX]
    return (ticket.description or "").strip()[:RESOLUTION_MAX]


def build_entry(ticket: Ticket, agent_comments: list[Comment]) -> KBEntry | None:
    if ticket.status not in ELIGIBLE_STATUSES:
        return None
    resolution = mask_pii(_resolution_text(ticket, agent_comments))
    title = (ticket.title or "").strip()
    category = (ticket.category or "").strip()
    description = mask_pii((ticket.description or "").strip())
    document = mask_pii(
        f"Title: {title}\nCategory: {category}\nDescription: {description}\nResolution: {resolution}"
    )[:DOC_MAX]
    snippet = _truncate(resolution, SNIPPET_MAX)
    content_hash = hashlib.sha256(document.encode("utf-8")).hexdigest()
    return KBEntry(
        ticket_id=ticket.id,
        title=title,
        category=category,
        status=ticket.status,
        document=document,
        resolution_snippet=snippet,
        content_hash=content_hash,
        indexed_at=datetime.now(UTC).isoformat(),
    )


def _is_eligible(ticket: Ticket) -> bool:
    return ticket.status in ELIGIBLE_STATUSES


def _agent_comments_for(ticket: Ticket) -> list[Comment]:
    comments = sorted(ticket.comments or [], key=lambda c: (c.created_at, c.id))
    return [c for c in comments if c.author is not None and c.author.role == UserRole.AGENT.value]


class KBStore:
    def __init__(
        self,
        *,
        persist_path: str | Path | None = None,
        collection_name: str | None = None,
        embedding_provider: EmbeddingProvider | None = None,
        top_k: int | None = None,
        embed_batch_size: int | None = None,
    ) -> None:
        self._persist_path = str(Path(persist_path or settings.chroma_path))
        self._collection_name = collection_name or settings.kb_collection_name
        self._embedding_provider = embedding_provider
        self._top_k = top_k or settings.kb_top_k
        self._embed_batch_size = embed_batch_size or settings.kb_embed_batch_size
        self._client: Any = None
        self._collection: Any = None

    @property
    def collection_name(self) -> str:
        return self._collection_name

    def _provider(self) -> EmbeddingProvider:
        if self._embedding_provider is None:
            self._embedding_provider = GeminiEmbeddingProvider()
        return self._embedding_provider

    def _get_collection(self) -> Any:
        if self._collection is not None:
            return self._collection
        try:
            import chromadb  # type: ignore

            Path(self._persist_path).mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(path=self._persist_path)
            self._collection = self._client.get_or_create_collection(
                name=self._collection_name,
                metadata={"hnsw:space": "cosine"},
            )
            return self._collection
        except Exception as exc:
            logger.warning("KB collection unavailable: %s", type(exc).__name__)
            raise KnowledgeBaseUnavailableError() from exc

    def warm(self) -> None:
        """Warm embedding client lazily; no-op if key missing."""
        key = settings.gemini_api_key
        if key is None or not key.get_secret_value().strip():
            return
        try:
            self._provider()
        except KnowledgeBaseUnavailableError:
            logger.warning("KB embedding provider warmup skipped (unavailable)")

    def ensure_indexed(self, db: Session) -> None:
        key = settings.gemini_api_key
        if key is None or not key.get_secret_value().strip():
            return
        try:
            col = self._get_collection()
            count = col.count()
            if count == 0:
                self.reindex(db)
        except KnowledgeBaseUnavailableError:
            logger.warning("KB auto-index skipped (unavailable)")
        except Exception:
            logger.warning("KB auto-index failed", exc_info=True)

    def _load_eligible(self, db: Session) -> list[Ticket]:
        return list(
            db.scalars(
                select(Ticket)
                .where(Ticket.status.in_(ELIGIBLE_STATUSES))
                .options(selectinload(Ticket.comments).selectinload(Comment.author))
                .order_by(Ticket.id)
            ).all()
        )

    def _existing_hashes(self, col: Any) -> dict[str, str]:
        try:
            result = col.get(include=["metadatas"])
        except Exception:  # noqa: BLE001
            return {}
        ids = result.get("ids") or []
        metadatas = result.get("metadatas") or []
        out: dict[str, str] = {}
        for kb_id, meta in zip(ids, metadatas):
            if isinstance(meta, dict):
                out[str(kb_id)] = str(meta.get("content_hash") or "")
        return out

    def _upsert_entries(self, col: Any, entries: list[KBEntry]) -> None:
        if not entries:
            return
        provider = self._provider()
        batch = self._embed_batch_size
        for i in range(0, len(entries), batch):
            chunk = entries[i : i + batch]
            embeddings = provider.embed_documents([e.document for e in chunk])
            col.upsert(
                ids=[_kb_id(e.ticket_id) for e in chunk],
                embeddings=embeddings,
                documents=[e.document for e in chunk],
                metadatas=[
                    {
                        "ticket_id": e.ticket_id,
                        "title": e.title,
                        "category": e.category,
                        "status": e.status,
                        "resolution_snippet": e.resolution_snippet,
                        "content_hash": e.content_hash,
                        "indexed_at": e.indexed_at,
                    }
                    for e in chunk
                ],
            )

    def reindex(self, db: Session) -> KbReindexResponse:
        col = self._get_collection()
        tickets = self._load_eligible(db)
        existing = self._existing_hashes(col)
        eligible_ids = set()
        to_upsert: list[KBEntry] = []
        skipped = 0
        for ticket in tickets:
            entry = build_entry(ticket, _agent_comments_for(ticket))
            if entry is None:
                continue
            kid = _kb_id(entry.ticket_id)
            eligible_ids.add(kid)
            if existing.get(kid) == entry.content_hash:
                skipped += 1
                continue
            to_upsert.append(entry)
        stale = [kid for kid in existing if kid not in eligible_ids]
        if to_upsert:
            self._upsert_entries(col, to_upsert)
        removed = 0
        if stale:
            col.delete(ids=stale)
            removed = len(stale)
        indexed = len(to_upsert)
        total = indexed + skipped
        return KbReindexResponse(indexed=indexed, skipped=skipped, removed=removed, total=total)

    def _provider_configured(self) -> bool:
        key = settings.gemini_api_key
        return key is not None and bool(key.get_secret_value().strip())

    def sync_ticket(self, db: Session, ticket_id: int) -> None:
        if not self._provider_configured():
            return
        try:
            col = self._get_collection()
            ticket = db.scalar(
                select(Ticket)
                .where(Ticket.id == ticket_id)
                .options(selectinload(Ticket.comments).selectinload(Comment.author))
            )
            if ticket is None or not _is_eligible(ticket):
                col.delete(ids=[_kb_id(ticket_id)])
                return
            entry = build_entry(ticket, _agent_comments_for(ticket))
            if entry is None:
                col.delete(ids=[_kb_id(ticket_id)])
                return
            existing = col.get(ids=[_kb_id(ticket_id)], include=["metadatas"])
            metas = existing.get("metadatas") or []
            if metas and isinstance(metas[0], dict) and metas[0].get("content_hash") == entry.content_hash:
                return
            self._upsert_entries(col, [entry])
        except KnowledgeBaseUnavailableError:
            logger.info("KB sync skipped (unavailable) for ticket %s", ticket_id)
        except Exception:
            logger.warning("KB sync failed for ticket %s", ticket_id, exc_info=True)

    def remove_ticket(self, ticket_id: int) -> None:
        if not self._provider_configured():
            return
        try:
            col = self._get_collection()
            col.delete(ids=[_kb_id(ticket_id)])
        except KnowledgeBaseUnavailableError:
            logger.info("KB remove skipped (unavailable) for ticket %s", ticket_id)
        except Exception:
            logger.warning("KB remove failed for ticket %s", ticket_id, exc_info=True)

    def search(
        self,
        db: Session,
        *,
        query: str,
        exclude_ticket_id: int | None,
        caller: User,
    ) -> SimilarTicketsResponse:
        q = (query or "").strip()
        if not q:
            return SimilarTicketsResponse(items=[])
        col = self._get_collection()
        total_count = 0
        with contextlib.suppress(Exception):
            total_count = col.count()
        if total_count <= 0:
            return SimilarTicketsResponse(items=[])
        n_results = min(max(self._top_k + 1, self._top_k), total_count)
        if exclude_ticket_id is not None:
            n_results = min(self._top_k + 1, total_count)
        try:
            query_embedding = self._provider().embed_query(q)
            result = col.query(
                query_embeddings=[query_embedding],
                n_results=max(1, n_results),
                include=["metadatas", "distances"],
            )
        except KnowledgeBaseUnavailableError:
            raise
        except Exception as exc:
            logger.warning("KB query failed: %s", type(exc).__name__)
            raise KnowledgeBaseUnavailableError() from exc

        ids = (result.get("ids") or [[]])[0]
        metas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]
        candidates: list[tuple[float, int, dict[str, Any]]] = []
        for kid, meta, dist in zip(ids, metas, distances):
            tid = _ticket_id_from_kb_id(str(kid))
            if tid is None or not isinstance(meta, dict):
                continue
            if exclude_ticket_id is not None and tid == exclude_ticket_id:
                continue
            try:
                distance = float(dist)
            except (TypeError, ValueError):
                distance = 1.0
            similarity = max(0.0, min(1.0, 1.0 - distance))
            candidates.append((similarity, tid, meta))

        # authoritative metadata/eligibility from SQLite
        ticket_ids = [tid for _, tid, _ in candidates]
        rows: dict[int, Ticket] = {}
        if ticket_ids:
            rows = {
                t.id: t
                for t in db.scalars(select(Ticket).where(Ticket.id.in_(ticket_ids))).all()
            }

        items: list[SimilarTicketMatch] = []
        for similarity, tid, meta in candidates:
            ticket = rows.get(tid)
            if ticket is None or not _is_eligible(ticket):
                continue
            # exclude still-eligible but just in case
            if exclude_ticket_id is not None and tid == exclude_ticket_id:
                continue
            snippet = str(meta.get("resolution_snippet") or "")
            snippet = _truncate(mask_pii(snippet), SNIPPET_MAX)
            status_val = ticket.status
            category_val = ticket.category
            navigable = caller.role == UserRole.AGENT.value or ticket.reporter_id == caller.id
            items.append(
                SimilarTicketMatch(
                    ticket_id=tid,
                    title=ticket.title,
                    category=TicketCategory(category_val),
                    status=TicketStatus(status_val),
                    resolution_snippet=snippet,
                    similarity=round(max(0.0, min(1.0, similarity)), 4),
                    navigable=navigable,
                )
            )

        items.sort(key=lambda m: (-m.similarity, m.ticket_id))
        return SimilarTicketsResponse(items=items[: self._top_k])


_default_store: KBStore | None = None


def get_kb_store() -> KBStore:
    global _default_store
    if _default_store is None:
        _default_store = KBStore()
    return _default_store


def set_kb_store(store: KBStore | None) -> None:
    global _default_store
    _default_store = store


def reset_kb_store_for_tests() -> None:
    global _default_store
    _default_store = None
