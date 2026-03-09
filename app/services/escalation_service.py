"""Escalation service backed by persistent storage."""

from app.domain.models import ChatSession
from app.repositories import get_repository_registry
from app.utils.logging import get_logger

logger = get_logger(__name__)


async def log_escalation(
    phone_number: str,
    reason: str,
    session: ChatSession | None = None,
    transcript_summary: str | None = None,
) -> None:
    """Persist escalation events for manual follow-up."""
    payload = {
        "conversation_id": session.conversation_id if session else None,
        "phone_number": phone_number,
        "reason": reason,
        "transcript_summary": transcript_summary,
        "emergency": bool(session.is_emergency) if session else False,
    }
    try:
        repos = get_repository_registry()
        await repos.escalations.create_escalation(payload)
    except Exception as exc:
        logger.warning(
            "Escalation persistence failed | phone=%s | reason=%s | error=%s",
            phone_number,
            reason,
            exc,
        )

    session_state = session.state.value if session else "unknown"
    logger.warning(
        "Escalation triggered | phone=%s | reason=%s | state=%s",
        phone_number,
        reason,
        session_state,
    )
