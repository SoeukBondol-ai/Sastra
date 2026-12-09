from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.api.v1.router import router as api_v1_router
from app.database import create_database_engine, database_sessions, database_url
from app.documents import router as documents_router
from app.settings import cors_origins
from app.storage import StorageUnavailable


class HealthResponse(BaseModel):
    status: str = "ok"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    url = database_url()
    engine = create_database_engine(url) if url is not None else None
    app.state.database_sessions = database_sessions(engine) if engine else None
    try:
        yield
    finally:
        if engine is not None:
            await run_in_threadpool(engine.dispose)


def create_app() -> FastAPI:
    app = FastAPI(title="Sastra API", version="1.0.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins(),
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
        allow_credentials=False,
    )
    app.include_router(api_v1_router)
    # Preserve early clients while documenting only the canonical v1 contract.
    app.include_router(documents_router, prefix="/api", include_in_schema=False)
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
