import unicodedata
from uuid import uuid4

import pytest

from app.extraction import ExtractedDocument, ExtractedPage
from app.retrieval import document_chunks
from app.text import chunk_spans, search_terms, splits_cluster


def test_english_words_are_case_folded():
    assert search_terms("Rice FARMING, rice.") == ["rice", "farming", "rice"]


def test_khmer_runs_become_character_bigrams():
    assert search_terms("ខ្មែរ") == ["ខ្", "្ម", "មែ", "ែរ"]
    assert search_terms("ក") == ["ក"]


def test_khmer_punctuation_and_spaces_separate_runs():
    assert search_terms("កក។ខខ គគ\u200bឃឃ") == ["កក", "ខខ", "គគ", "ឃឃ"]


def test_mixed_text_needs_no_language_detection():
    assert search_terms("Mekong ទន្លេ 2024") == [
        "mekong",
        "ទន",
        "ន្",
        "្ល",
        "លេ",
        "2024",
    ]


def test_terms_are_unicode_normalized():
    decomposed = unicodedata.normalize("NFD", "Café")
    assert search_terms(decomposed) == search_terms("café") == ["café"]


def test_punctuation_only_text_has_no_terms():
    assert search_terms(" ... ។ ? ") == []


@pytest.mark.parametrize("text", ["", "   \n\t"])
def test_blank_text_has_no_chunks(text):
    assert chunk_spans(text) == []


def test_chunks_cover_text_with_overlap_and_trimmed_edges():
    text = "  " + "សាស្ត្រ ជាឯកសារស្រាវជ្រាវ ភាសាខ្មែរ។ English words. " * 50
    spans = chunk_spans(text, size=200, overlap=40)

    assert len(spans) > 2
    assert spans[0].start == 2
    assert spans[-1].end == len(text.rstrip())
    for span in spans:
        chunk = text[span.start : span.end]
        assert chunk == chunk.strip()
        assert span.end - span.start <= 200
    for previous, current in zip(spans, spans[1:], strict=False):
        assert previous.start < current.start < previous.end


def test_chunks_never_split_khmer_clusters_without_spaces():
    text = "ក្សត្រ" * 200
    for span in chunk_spans(text, size=100, overlap=20):
        assert not splits_cluster(text, span.start)
        assert not splits_cluster(text, span.end)


def test_overlap_must_be_smaller_than_chunk_size():
    with pytest.raises(ValueError):
        chunk_spans("text", size=10, overlap=10)


def test_document_chunks_keep_page_references_and_offsets():
    document_id = uuid4()
    pages = (
        ExtractedPage(document_id, 1, "First page evidence."),
        ExtractedPage(document_id, 2, "", "no_extractable_text"),
        ExtractedPage(document_id, 3, "  ទំព័រទីបី Third page  "),
    )
    chunks = document_chunks(ExtractedDocument(document_id, pages))

    assert [(c.page_number, c.chunk_index) for c in chunks] == [(1, 0), (3, 0)]
    for chunk in chunks:
        page_text = pages[chunk.page_number - 1].text
        assert page_text[chunk.char_start : chunk.char_end] == chunk.text
        assert chunk.document_id == document_id
    assert chunks[1].text == "ទំព័រទីបី Third page"
