"""Answer questions from retrieved passages, with verifiable page citations."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.answering import AnswerGenerator, AnswerStatus, GenerationUnavailable
from app.database import get_document_repository
from app.storage import DocumentRepository
from app.text import search_terms

router = APIRouter(prefix="/answers", tags=["answers"])

Repository = Annotated[DocumentRepository, Depends(get_document_repository)]


def get_answer_generator(request: Request) -> AnswerGenerator:
    return request.app.state.answer_generator


Generator = Annotated[AnswerGenerator, Depends(get_answer_generator)]


class AnswerRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    passages: int = Field(default=5, ge=1, le=10)


class CitationResponse(BaseModel):
    """The quote equals the cited page's text[char_start:char_end]."""

    document_id: str
    filename: str
    page_number: int
    char_start: int
    char_end: int
    quote: str


class AnswerResponse(BaseModel):
    question: str
    status: AnswerStatus
    answer: str | None
    citations: list[CitationResponse]
    generator: str


@router.post(
    "",
    response_model=AnswerResponse,
    responses={503: {"description": "Storage or answer generation is unavailable."}},
)
async def answer_question(
    body: AnswerRequest, repository: Repository, generator: Generator
) -> AnswerResponse:
    """Retrieve passages, then answer only from them or report missing evidence."""
    terms = search_terms(body.question)
    if not terms:
        raise HTTPException(422, "The question has no searchable words.")
    passages = await run_in_threadpool(repository.search, terms, body.passages)
    try:
        answer = await generator.answer(body.question, passages)
    except GenerationUnavailable:
        raise HTTPException(
            503, "Answer generation is unavailable. Try again later."
        ) from None
    return AnswerResponse(
        question=body.question,
        status=answer.status,
        answer=answer.text,
        citations=[
            CitationResponse.model_validate(c, from_attributes=True)
            for c in answer.citations
        ],
        generator=generator.name,
    )
