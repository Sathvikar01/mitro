from __future__ import annotations

import asyncio
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from serene_reads.ai.sarvam import SarvamClient
from serene_reads.api import router
from serene_reads.auth import TokenVerifier
from serene_reads.companion.routes import router as companion_router
from serene_reads.companion.telegram import Telegram
from serene_reads.config import Settings, get_settings
from serene_reads.db import Database
from serene_reads.errors import install_error_handlers

if sys.platform == "win32":  # psycopg needs a selector loop on Windows (local development).
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = settings
        app.state.db = Database(settings.database_url.get_secret_value())
        app.state.sarvam = SarvamClient(settings)
        app.state.telegram = Telegram(settings)
        app.state.verifier = TokenVerifier(settings.supabase_url)
        await app.state.db.pool.open()
        try:
            yield
        finally:
            await app.state.telegram.close()
            await app.state.sarvam.close()
            await app.state.db.pool.close()

    app = FastAPI(
        title="Serene Reads API",
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/api/v1/docs",
        openapi_url="/api/v1/openapi.json",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in settings.allowed_origins.split(",") if o.strip()],
        allow_methods=["*"],
        allow_headers=["authorization", "content-type"],
    )
    install_error_handlers(app)
    app.include_router(router)
    app.include_router(companion_router)
    return app


app = create_app()
