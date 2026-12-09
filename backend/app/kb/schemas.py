"""Pydantic schemas for the knowledge-base endpoints."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas import TicketCategory, TicketStatus


class SimilarTicketsRequest(BaseModel):
    """Request for semantically similar resolved/closed tickets."""

    model_config = ConfigDict(str_strip_whitespace=True)

    query: Annotated[str, Field(min_length=1, max_length=2000)]
    exclude_ticket_id: Annotated[int | None, Field(default=None, ge=1)] = None

    @field_validator("query")
    @classmethod
    def query_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("query must not be empty")
        return value


class SimilarTicketMatch(BaseModel):
    """One similar-ticket match."""

    ticket_id: Annotated[int, Field(ge=1)]
    title: Annotated[str, Field(min_length=1)]
    category: TicketCategory
    status: TicketStatus
    resolution_snippet: Annotated[str, Field(max_length=500)]
    similarity: Annotated[float, Field(ge=0.0, le=1.0)]
    navigable: bool


class SimilarTicketsResponse(BaseModel):
    """Top similar-ticket matches."""

    items: list[SimilarTicketMatch] = Field(default_factory=list, max_length=3)


class KbReindexResponse(BaseModel):
    """Result of a full knowledge-base rebuild."""

    indexed: Annotated[int, Field(ge=0)]
    skipped: Annotated[int, Field(ge=0)]
    removed: Annotated[int, Field(ge=0)]
    total: Annotated[int, Field(ge=0)]
