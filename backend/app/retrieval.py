"""Okapi BM25 keyword ranking over page chunks.

Storage supplies the candidate chunks (every chunk containing at least one
query term) and corpus statistics; ranking stays here so that the PostgreSQL
repository and test doubles score identically.
"""

import math
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from uuid import UUID

from app.extraction import ExtractedDocument
from app.text import chunk_spans, search_terms

K1 = 1.2
B = 0.75


@dataclass(frozen=True)
class Chunk:
    """A searchable passage; offsets index into its page's stored text."""

    document_id: UUID
    page_number: int
    chunk_index: int
    char_start: int
    char_end: int
    text: str
    terms: tuple[str, ...]


@dataclass(frozen=True)
class CandidateChunk:
    chunk: Chunk
    filename: str


@dataclass(frozen=True)
class SearchHit:
    document_id: UUID
    filename: str
    page_number: int
    chunk_index: int
    char_start: int
    char_end: int
    text: str
    score: float


def document_chunks(document: ExtractedDocument) -> list[Chunk]:
    chunks = []
    for page in document.pages:
        for index, span in enumerate(chunk_spans(page.text)):
            text = page.text[span.start : span.end]
            chunks.append(
                Chunk(
                    document_id=document.document_id,
                    page_number=page.page_number,
                    chunk_index=index,
                    char_start=span.start,
                    char_end=span.end,
                    text=text,
                    terms=tuple(search_terms(text)),
                )
            )
    return chunks


def rank_bm25(
    query_terms: Sequence[str],
    candidates: Iterable[CandidateChunk],
    total_chunks: int,
    average_terms: float,
    limit: int,
) -> list[SearchHit]:
    """Rank candidates; ties keep a stable document/page/chunk order."""
    query = set(query_terms)
    candidates = list(candidates)
    if not query or not candidates or total_chunks < 1:
        return []
    frequencies = [Counter(c.chunk.terms) for c in candidates]
    document_frequency = Counter(
        term for counts in frequencies for term in query if term in counts
    )
    idf = {
        term: math.log(1 + (total_chunks - df + 0.5) / (df + 0.5))
        for term, df in document_frequency.items()
    }
    average = average_terms or 1.0
    hits = []
    for candidate, counts in zip(candidates, frequencies, strict=True):
        chunk = candidate.chunk
        length_norm = K1 * (1 - B + B * len(chunk.terms) / average)
        score = sum(
            idf[term] * counts[term] * (K1 + 1) / (counts[term] + length_norm)
            for term in query
            if term in counts
        )
        if score > 0:
            hits.append(
                SearchHit(
                    document_id=chunk.document_id,
                    filename=candidate.filename,
                    page_number=chunk.page_number,
                    chunk_index=chunk.chunk_index,
                    char_start=chunk.char_start,
                    char_end=chunk.char_end,
                    text=chunk.text,
                    score=score,
                )
            )
    hits.sort(
        key=lambda hit: (
            -hit.score,
            str(hit.document_id),
            hit.page_number,
            hit.chunk_index,
        )
    )
    return hits[:limit]
