from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.answering import create_generator
from app.api.v1.router import router as api_v1_router
from app.database import create_database_engine, database_sessions
from app.documents import legacy_router
from app.settings import Settings, load_settings
from app.storage import StorageUnavailable


class HealthResponse(BaseModel):
    status: str = "ok"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    url = app.state.settings.database_url
    engine = create_database_engine(url) if url is not None else None
    app.state.database_sessions = database_sessions(engine) if engine else None
    try:
        yield
    finally:
        if engine is not None:
            await run_in_threadpool(engine.dispose)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the API; invalid configuration fails here, before serving requests."""
    settings = settings or load_settings()
    app = FastAPI(title="Sastra API", version="1.0.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.answer_generator = create_generator(
        settings.answer_generator, settings.llm
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
        allow_credentials=False,
    )
    app.include_router(api_v1_router)
    # Preserve early clients while documenting only the canonical v1 contract.
    app.include_router(legacy_router, prefix="/api", include_in_schema=False)
    app.add_exception_handler(StorageUnavailable, storage_unavailable)
    app.add_api_route("/health", health, response_model=HealthResponse)
    return app


async def storage_unavailable(
    request: Request, error: StorageUnavailable
) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={"detail": "Document storage is unavailable. Try again later."},
    )


async def health() -> HealthResponse:
    """Report API liveness without requiring external services."""
    return HealthResponse()


app = create_app()
