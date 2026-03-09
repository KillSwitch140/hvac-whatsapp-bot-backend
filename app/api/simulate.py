"""Simulation API routes for local deterministic testing."""

from uuid import uuid4

from fastapi import APIRouter, HTTPException

from app.config import settings
from app.domain.models import InboundMessage, SimulationRequest, SimulationResponse
from app.orchestration.router import process_inbound_message
from app.utils.dates import utc_now

router = APIRouter(tags=["simulate"])


@router.post("/simulate", response_model=SimulationResponse)
async def simulate_chat(request: SimulationRequest) -> SimulationResponse:
    """Simulate an inbound message without WhatsApp provider dependencies."""
    if not settings.is_supabase_configured:
        raise HTTPException(
            status_code=503,
            detail=(
                "Supabase is not configured. Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY "
                "to use /simulate."
            ),
        )

    inbound = InboundMessage(
        provider="simulate",
        provider_message_id=f"sim_{uuid4().hex}",
        phone_number=request.phone_number,
        timestamp=utc_now(),
        message_type=request.message_type,
        text=request.text,
        button_id=request.button_id,
        list_row_id=request.list_row_id,
        raw_payload=request.model_dump(),
    )

    session, outbound_messages = await process_inbound_message(inbound)
    return SimulationResponse(session=session, outbound_messages=outbound_messages)
