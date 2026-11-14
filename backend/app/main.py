from fastapi import FastAPI
from pydantic import BaseModel

from app.documents import router as documents_router


class HealthResponse(BaseModel):
    status: str = "ok"


app = FastAPI(title="Sastra API")
app.include_router(documents_router)


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Report API liveness without requiring external services."""
    return HealthResponse()
