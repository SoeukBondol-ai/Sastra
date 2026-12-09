import asyncio
import json
from pathlib import Path

import pytest

from app.answering import ExtractiveAnswerGenerator
from app.evaluation import (
    InMemoryIndex,
    PageRef,
    evaluate,
    first_relevant_rank,
    load_questions,
    main,
    percentile,
    ranked_pages,
    recall_at_k,
)
from app.retrieval import SearchHit

SYNTHETIC = Path(__file__).resolve().parents[1] / "evaluation" / "synthetic"
A1, A2, B1, C1 = (PageRef("a", 1), PageRef("a", 2), PageRef("b", 1), PageRef("c", 1))


def test_ranking_metrics():
    pages = [B1, A1, C1]
    assert recall_at_k(pages, [A1, A2], 2) == 0.5
    assert recall_at_k(pages, [A1], 1) == 0.0
    assert first_relevant_rank(pages, [A1, C1]) == 2
    assert first_relevant_rank(pages, [A2]) is None


def test_chunks_of_one_page_count_once():
    def hit(page):
        return SearchHit(None, page.filename, page.page_number, 0, 0, 1, "x", 1.0)

    assert ranked_pages([hit(A1), hit(A1), hit(B1), hit(A1)]) == [A1, B1]


def test_nearest_rank_percentiles():
    values = [5, 1, 4, 2, 3]
    assert percentile(values, 0.5) == 3
    assert percentile(values, 0.95) == 5
    assert percentile([], 0.5) == 0.0


def write_jsonl(path, rows):
    path.write_text("\n".join(json.dumps(row) for row in rows), "utf-8")


@pytest.mark.parametrize(
    "rows,message",
    [
        ([{"id": "1", "question": "q"}], "invalid question"),
        ([{"id": "1", "question": "q", "answerable": True}], "without pages"),
        (
            [
                {"id": "1", "question": "q", "answerable": False},
                {"id": "1", "question": "r", "answerable": False},
            ],
            "unique",
        ),
    ],
)
def test_invalid_question_sets_are_rejected(tmp_path, rows, message):
    path = tmp_path / "questions.jsonl"
    write_jsonl(path, rows)
    with pytest.raises(ValueError, match=message):
        load_questions(path)


def test_report_scores_retrieval_answers_and_refusals(tmp_path):
    index = InMemoryIndex(
        {"rice.pdf": ["Rice needs monsoon rain.", "Canals help."], "x.pdf": ["Other."]}
    )
    path = tmp_path / "questions.jsonl"
    write_jsonl(
        path,
        [
            {
                "id": "hit",
                "language": "en",
                "question": "Does rice need monsoon rain?",
                "relevant": [{"filename": "rice.pdf", "page_number": 1}],
                "answerable": True,
            },
            {
                "id": "wrong-page",
                "language": "en",
                "question": "Do canals help?",
                "relevant": [{"filename": "x.pdf", "page_number": 1}],
                "answerable": True,
            },
            {
                "id": "none",
                "language": "km",
                "question": "volcano",
                "answerable": False,
            },
        ],
    )
    questions = load_questions(path)
    report = asyncio.run(evaluate(questions, index.search, ExtractiveAnswerGenerator()))

    assert report["questions"] == 3
    assert report["retrieval"]["questions"] == 2
    assert report["retrieval"]["recall_at_5"] == 0.5
    assert report["retrieval"]["mrr"] == 0.5
    assert report["answers"]["answered_when_answerable"] == 1.0
    assert report["answers"]["citation_page_precision"] == 0.5
    assert report["answers"]["refused_when_unanswerable"] == 1.0
    assert report["by_language"]["km"] == {
        "questions": 0,
        "recall_at_5": None,
        "mrr": None,
    }


def test_synthetic_smoke_set_runs_from_the_command_line(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("SASTRA_ANSWER_GENERATOR", raising=False)
    output = tmp_path / "report.json"
    main(
        [
            "--corpus",
            str(SYNTHETIC / "corpus.json"),
            "--questions",
            str(SYNTHETIC / "questions.jsonl"),
            "--output",
            str(output),
        ]
    )
    report = json.loads(output.read_text("utf-8"))
    assert json.loads(capsys.readouterr().out) == report
    assert report["questions"] == 14
    assert set(report["by_language"]) == {"en", "km", "mixed"}
    # A regression guard for the pipeline, not evidence of real-world accuracy.
    assert report["retrieval"]["recall_at_5"] >= 0.9
    assert report["answers"]["refused_when_unanswerable"] >= 0.6
