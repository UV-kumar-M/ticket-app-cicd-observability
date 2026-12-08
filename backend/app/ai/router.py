"""AI endpoints."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.ai.chat import stream_chat
from app.ai.triage import suggest_triage
from app.auth import CurrentUser
from app.schemas import ChatRequest, TriageRequest, TriageResponse

router = APIRouter(prefix="/ai", tags=["AI"])


@router.post(
    "/triage",
    response_model=TriageResponse,
    summary="Suggest ticket triage",
    description=(
        "Returns an AI triage suggestion or a safe manual-triage fallback. "
        "PII is masked before any external provider call."
    ),
)
async def triage_ticket(
    payload: TriageRequest,
    _current_user: CurrentUser,
) -> TriageResponse:
    return await suggest_triage(payload)


@router.post(
    "/chat",
    summary="Stream support assistant response",
    description=(
        "Streams an assistant response as plain text. PII is masked before "
        "any external provider call."
    ),
)
async def chat(
    payload: ChatRequest,
    _current_user: CurrentUser,
) -> StreamingResponse:
    return StreamingResponse(
        stream_chat(payload),
        media_type="text/plain; charset=utf-8",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
