"""Keyword search over stored page chunks, returning page-level evidence."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from app.database import get_document_repository
from app.storage import DocumentRepository
from app.text import search_terms

router = APIRouter(prefix="/search", tags=["search"])

Repository = Annotated[DocumentRepository, Depends(get_document_repository)]


class SearchResult(BaseModel):
    """A passage; char_start/char_end index into the page's stored text."""

    document_id: UUID
    filename: str
    page_number: int
    chunk_index: int
    char_start: int
    char_end: int
    text: str
    score: float


class SearchResponse(BaseModel):
    query: str
    results: list[SearchResult]


@router.get("", response_model=SearchResponse)
async def search(
    repository: Repository,
    q: Annotated[str, Query(min_length=1, max_length=500)],
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> SearchResponse:
    """Rank passages with BM25 over English words and Khmer character bigrams."""
    terms = search_terms(q)
    if not terms:
        raise HTTPException(422, "The query has no searchable words.")
    hits = await run_in_threadpool(repository.search, terms, limit)
    return SearchResponse(
        query=q,
        results=[
            SearchResult.model_validate(hit, from_attributes=True) for hit in hits
        ],
    )
