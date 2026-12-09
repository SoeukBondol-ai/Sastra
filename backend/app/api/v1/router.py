from fastapi import APIRouter

from app.documents import router as documents_router
from app.search import router as search_router

router = APIRouter(prefix="/api/v1")
router.include_router(documents_router)
router.include_router(search_router)
