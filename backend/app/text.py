"""Language-aware search terms and page chunks for Khmer and English text.

Khmer is written without spaces between words, and no Khmer word segmenter is
assumed here. Khmer runs are indexed as overlapping character bigrams, which
match inside words without a dictionary; Latin and other scripts are indexed
as whole case-folded words. Queries and documents use the same function, so
mixed-language text needs no language detection.
"""

import re
import unicodedata
from dataclasses import dataclass

# Khmer letters, vowels, signs and digits; excludes Khmer punctuation such as
# the sentence-ending ។ and ៕ so that they separate runs.
KHMER_RUN = "[\u1780-\u17d3\u17d7\u17dc\u17dd\u17e0-\u17e9\u19e0-\u19ff]+"
TERM_PATTERN = re.compile(rf"(?P<khmer>{KHMER_RUN})|(?P<word>[^\W_]+)")

COENG = "\u17d2"  # Joins the next consonant below the previous one.
BREAK_CHARACTERS = "\n\u17d4\u17d5.!?;:,\u200b \t"  # \u17d4 is ។, \u17d5 is ៕


def normalize(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def term_groups(text: str) -> list[list[str]]:
    """Terms per word (spaced scripts) or per Khmer run, in text order."""
    groups: list[list[str]] = []
    for match in TERM_PATTERN.finditer(normalize(text)):
        if khmer := match.group("khmer"):
            if len(khmer) == 1:
                groups.append([khmer])
            else:
                groups.append([khmer[i : i + 2] for i in range(len(khmer) - 1)])
        else:
            groups.append([match.group("word")])
    return groups


def search_terms(text: str) -> list[str]:
    """Return terms in text order, with repeats, for BM25 term frequencies."""
    return [term for group in term_groups(text) for term in group]


@dataclass(frozen=True)
class TextSpan:
    """A half-open character range [start, end) into the original page text."""

    start: int
    end: int


def splits_cluster(text: str, index: int) -> bool:
    """True if a cut before index would separate a Khmer cluster's parts."""
    if index <= 0 or index >= len(text):
        return False
    following = unicodedata.category(text[index])
    return following in {"Mn", "Mc"} or text[index - 1] == COENG


def safe_cut(text: str, index: int, lower: int) -> int:
    while index > lower and splits_cluster(text, index):
        index -= 1
    return index


def chunk_spans(text: str, size: int = 800, overlap: int = 120) -> list[TextSpan]:
    """Split one page's text into overlapping spans that never cross pages.

    Cuts prefer line, sentence (including Khmer ។) and word boundaries in the
    second half of a chunk, and never separate a Khmer consonant from its
    marks or subscripts. Whitespace-only text has no spans.
    """
    if overlap >= size:
        raise ValueError("overlap must be smaller than size")
    spans: list[TextSpan] = []
    start = 0
    length = len(text)
    while start < length:
        end = min(start + size, length)
        if end < length:
            window = text[start + size // 2 : end]
            breaks = [window.rfind(character) for character in BREAK_CHARACTERS]
            best = max(breaks)
            if best >= 0:
                end = start + size // 2 + best + 1
            else:
                end = safe_cut(text, end, start + 1)

        span_start = start + (len(text[start:end]) - len(text[start:end].lstrip()))
        span_end = start + len(text[start:end].rstrip())
        if span_start < span_end:
            spans.append(TextSpan(span_start, span_end))
        if end >= length:
            break

        next_start = safe_cut(text, max(end - overlap, start + 1), start + 1)
        # Start the overlap on a word boundary when one is available.
        boundaries = [text.find(character, next_start, end) for character in " \n"]
        if found := [index for index in boundaries if index >= 0]:
            next_start = min(found) + 1
        start = max(next_start, start + 1)
    return spans
