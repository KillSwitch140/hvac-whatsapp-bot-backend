"""Health API routes."""

from fastapi import APIRouter

from app.config import settings

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str | bool]:
    """Simple healthcheck endpoint."""
    return {
        "status": "ok",
        "supabase_configured": settings.is_supabase_configured,
    }
