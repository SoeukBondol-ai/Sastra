"""Evaluate retrieval and answers on a fixed question set.

Retrieval: Recall@k and MRR over source pages, plus search latency.
Answers: answered rate for answerable questions, the share of citations
that point to a relevant page, refusal rate for unanswerable questions,
and answer latency.

    # Synthetic smoke set, in memory (no database needed):
    uv run --locked python -m app.evaluation \\
        --corpus evaluation/synthetic/corpus.json \\
        --questions evaluation/synthetic/questions.jsonl

    # Documents already uploaded to the configured database, matched by
    # filename (keep filenames unique within the evaluated corpus):
    uv run --env-file .env --locked python -m app.evaluation \\
        --questions path/to/questions.jsonl

Relevance labels must be checked by people; this module only scores them.
"""

import argparse
import asyncio
import json
import math
import statistics
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

from app.answering import AnswerGenerator, create_generator
from app.extraction import ExtractedDocument, ExtractedPage
from app.retrieval import CandidateChunk, SearchHit, document_chunks, rank_bm25
from app.settings import load_settings
from app.text import search_terms

SearchFunction = Callable[[Sequence[str], int], Sequence[SearchHit]]


@dataclass(frozen=True)
class PageRef:
    filename: str
    page_number: int


@dataclass(frozen=True)
class Question:
    id: str
    language: str
    question: str
    relevant: tuple[PageRef, ...]
    answerable: bool


def load_questions(path: Path) -> list[Question]:
    questions = []
    for line_number, line in enumerate(path.read_text("utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
            question = Question(
                id=str(item["id"]),
                language=str(item.get("language", "unknown")),
                question=str(item["question"]),
                relevant=tuple(
                    PageRef(str(ref["filename"]), int(ref["page_number"]))
                    for ref in item.get("relevant", [])
                ),
                answerable=bool(item["answerable"]),
            )
        except (ValueError, KeyError, TypeError) as error:
            raise ValueError(f"{path}:{line_number}: invalid question") from error
        if question.answerable and not question.relevant:
            raise ValueError(f"{path}:{line_number}: answerable without pages")
        questions.append(question)
    if len({q.id for q in questions}) != len(questions):
        raise ValueError(f"{path}: question ids must be unique")
    return questions


class InMemoryIndex:
    """Index a JSON corpus exactly as uploads are indexed, without a database."""

    def __init__(self, documents: dict[str, Sequence[str]]) -> None:
        self.chunks: list[CandidateChunk] = []
        for filename, pages in documents.items():
            document_id = uuid4()
            document = ExtractedDocument(
                document_id,
                tuple(
                    ExtractedPage(document_id, number, text)
                    for number, text in enumerate(pages, start=1)
                ),
            )
            self.chunks.extend(
                CandidateChunk(chunk, filename) for chunk in document_chunks(document)
            )
        lengths = [len(c.chunk.terms) for c in self.chunks]
        self.average_terms = statistics.fmean(lengths) if lengths else 0.0

    @classmethod
    def from_file(cls, path: Path) -> "InMemoryIndex":
        data = json.loads(path.read_text("utf-8"))
        return cls({d["filename"]: d["pages"] for d in data["documents"]})

    def search(self, query_terms: Sequence[str], limit: int) -> list[SearchHit]:
        query = set(query_terms)
        candidates = [c for c in self.chunks if query & set(c.chunk.terms)]
        return rank_bm25(
            query_terms, candidates, len(self.chunks), self.average_terms, limit
        )


def ranked_pages(hits: Sequence[SearchHit]) -> list[PageRef]:
    """Pages in first-hit order; several chunks of one page count once."""
    pages = dict.fromkeys(PageRef(h.filename, h.page_number) for h in hits)
    return list(pages)


def recall_at_k(pages: Sequence[PageRef], relevant: Sequence[PageRef], k: int) -> float:
    return len(set(pages[:k]) & set(relevant)) / len(relevant)


def first_relevant_rank(
    pages: Sequence[PageRef], relevant: Sequence[PageRef]
) -> int | None:
    wanted = set(relevant)
    return next((i for i, page in enumerate(pages, 1) if page in wanted), None)


def percentile(values: Sequence[float], fraction: float) -> float:
    """Nearest-rank percentile; 0 for no values."""
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[max(0, math.ceil(fraction * len(ordered)) - 1)]


def mean(values: Sequence[float]) -> float | None:
    return statistics.fmean(values) if values else None


def retrieval_summary(rows: Sequence[dict[str, Any]], k: int) -> dict[str, Any]:
    labeled = [row for row in rows if row["answerable"]]
    return {
        "questions": len(labeled),
        f"recall_at_{k}": mean([row[f"recall_at_{k}"] for row in labeled]),
        "mrr": mean(
            [
                1 / row["first_relevant_rank"] if row["first_relevant_rank"] else 0.0
                for row in labeled
            ]
        ),
    }


async def evaluate(
    questions: Sequence[Question],
    search: SearchFunction,
    generator: AnswerGenerator,
    *,
    k: int = 5,
    depth: int = 10,
    passages: int = 5,
) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    search_ms: list[float] = []
    answer_ms: list[float] = []
    for question in questions:
        terms = search_terms(question.question)
        started = time.perf_counter()
        hits = list(search(terms, depth)) if terms else []
        search_ms.append((time.perf_counter() - started) * 1000)
        pages = ranked_pages(hits)

        started = time.perf_counter()
        answer = await generator.answer(question.question, hits[:passages])
        answer_ms.append((time.perf_counter() - started) * 1000)
        cited = [PageRef(c.filename, c.page_number) for c in answer.citations]

        row: dict[str, Any] = {
            "id": question.id,
            "language": question.language,
            "answerable": question.answerable,
            "status": answer.status,
            "cited_pages": [[p.filename, p.page_number] for p in cited],
            "relevant_citations": sum(p in set(question.relevant) for p in cited),
        }
        if question.answerable:
            row[f"recall_at_{k}"] = recall_at_k(pages, question.relevant, k)
            row["first_relevant_rank"] = first_relevant_rank(pages, question.relevant)
        rows.append(row)

    answerable = [r for r in rows if r["answerable"]]
    unanswerable = [r for r in rows if not r["answerable"]]
    answered = [r for r in answerable if r["status"] == "answered"]
    citations = sum(len(r["cited_pages"]) for r in answered)
    return {
        "generator": generator.name,
        "questions": len(rows),
        "retrieval": {
            **retrieval_summary(rows, k),
            "search_latency_ms": {
                "p50": percentile(search_ms, 0.5),
                "p95": percentile(search_ms, 0.95),
            },
        },
        "answers": {
            "answered_when_answerable": mean(
                [r["status"] == "answered" for r in answerable]
            ),
            "citation_page_precision": (
                sum(r["relevant_citations"] for r in answered) / citations
                if citations
                else None
            ),
            "refused_when_unanswerable": mean(
                [r["status"] == "insufficient_evidence" for r in unanswerable]
            ),
            "answer_latency_ms": {
                "p50": percentile(answer_ms, 0.5),
                "p95": percentile(answer_ms, 0.95),
            },
        },
        "by_language": {
            language: retrieval_summary(
                [r for r in rows if r["language"] == language], k
            )
            for language in sorted({r["language"] for r in rows})
        },
        "per_question": rows,
    }


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--questions", type=Path, required=True)
    parser.add_argument(
        "--corpus", type=Path, help="JSON corpus to index in memory instead of the DB"
    )
    parser.add_argument("--output", type=Path, help="write the JSON report here")
    args = parser.parse_args(argv)

    settings = load_settings()
    generator = create_generator(settings.answer_generator, settings.llm)
    questions = load_questions(args.questions)
    engine = None
    if args.corpus:
        search: SearchFunction = InMemoryIndex.from_file(args.corpus).search
    else:
        from app.database import create_database_engine, database_sessions
        from app.storage import SqlDocumentRepository

        if settings.database_url is None:
            raise SystemExit("Set SASTRA_DATABASE_URL or pass --corpus.")
        engine = create_database_engine(settings.database_url)
        search = SqlDocumentRepository(database_sessions(engine)).search
    try:
        report = asyncio.run(evaluate(questions, search, generator))
    finally:
        if engine is not None:
            engine.dispose()

    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(text + "\n", "utf-8")
    print(text)


if __name__ == "__main__":
    main()
