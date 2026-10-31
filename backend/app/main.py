from fastapi import FastAPI
from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str = "ok"


app = FastAPI(title="Sastra API")


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Report API liveness without requiring external services."""
    return HealthResponse()
