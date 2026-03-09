"""Application entrypoint for the HVAC WhatsApp backend."""

from __future__ import annotations

from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from app.api.health import router as health_router
from app.api.simulate import router as simulate_router
from app.api.whatsapp import router as whatsapp_router
from app.config import settings
from app.repositories import initialize_repositories, set_repository_registry


@asynccontextmanager
async def _lifespan(app: FastAPI):
    client: httpx.AsyncClient | None = None
    if settings.is_supabase_configured:
        client = httpx.AsyncClient(timeout=httpx.Timeout(20.0, connect=5.0))
        app.state.supabase_client = client
        initialize_repositories(client)
    else:
        app.state.supabase_client = None
        set_repository_registry(None)

    try:
        yield
    finally:
        set_repository_registry(None)
        if client is not None:
            await client.aclose()
        app.state.supabase_client = None


app = FastAPI(
    title="HVAC WhatsApp Automation Backend",
    version="1.0.0",
    lifespan=_lifespan,
)

app.include_router(health_router)
app.include_router(simulate_router)
app.include_router(whatsapp_router)


@app.get("/", tags=["health"])
def root() -> dict[str, str]:
    """Simple root status endpoint."""
    return {"status": "ok", "service": "hvac-whatsapp-backend"}
