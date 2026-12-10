from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from src.routers import health, separations, stems, voisen_webhook
from src.utils.config import create_config

# VOISEN's chunk route stores each part before it answers
HTTP_TIMEOUT_SECONDS = 60


def create_app(transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    """Tests pass a fake transport in place of the network."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.config = create_config()
        async with httpx.AsyncClient(
            transport=transport, timeout=HTTP_TIMEOUT_SECONDS
        ) as http_client:
            app.state.http_client = http_client
            yield

    app = FastAPI(
        title="separation-service",
        summary="Separator's service in front of the VOISEN API.",
        lifespan=lifespan,
    )
    app.include_router(health.router)
    app.include_router(separations.router)
    app.include_router(stems.router)
    app.include_router(voisen_webhook.router)
    return app


app = create_app()
