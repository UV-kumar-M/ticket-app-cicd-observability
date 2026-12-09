"""KB API router."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth import AgentUser, CurrentUser
from app.database import get_db
from app.exceptions import KnowledgeBaseUnavailableError
from app.kb.schemas import (
    KbReindexResponse,
    SimilarTicketsRequest,
    SimilarTicketsResponse,
)
from app.kb.store import KBStore, get_kb_store

DbSession = Annotated[Session, Depends(get_db)]
StoreDep = Annotated[KBStore, Depends(get_kb_store)]

router = APIRouter(prefix="/kb", tags=["Knowledge Base"])


@router.post(
    "/similar",
    response_model=SimilarTicketsResponse,
    summary="Find similar resolved tickets",
    description=(
        "Return up to three semantically similar resolved/closed tickets. "
        "Authenticated users only. Excludes the optional current ticket."
    ),
)
def find_similar_tickets(
    payload: SimilarTicketsRequest,
    current_user: CurrentUser,
    db: DbSession,
    store: StoreDep,
) -> SimilarTicketsResponse:
    try:
        return store.search(
            db,
            query=payload.query,
            exclude_ticket_id=payload.exclude_ticket_id,
            caller=current_user,
        )
    except KnowledgeBaseUnavailableError:
        raise
    except Exception as exc:
        raise KnowledgeBaseUnavailableError() from exc


@router.post(
    "/reindex",
    response_model=KbReindexResponse,
    summary="Rebuild knowledge base index",
    description="Rebuild the semantic index from eligible tickets. Agent role required.",
)
def reindex_knowledge_base(
    _agent: AgentUser,
    db: DbSession,
    store: StoreDep,
) -> KbReindexResponse:
    try:
        return store.reindex(db)
    except KnowledgeBaseUnavailableError:
        raise
    except Exception as exc:
        raise KnowledgeBaseUnavailableError() from exc
