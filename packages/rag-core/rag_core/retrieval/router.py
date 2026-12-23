"""Deterministic first-pass semantic vs analytical query routing."""

from __future__ import annotations

import re
import unicodedata
from enum import StrEnum


class QueryIntent(StrEnum):
    SEMANTIC = "semantic"
    ANALYTICAL = "analytical"


_ANALYTICAL_PATTERNS = (
    r"\b(sum|total|average|avg|mean|median|count|minimum|min|max|maximum)\b",
    r"\b(group\s+by|break\s+down|aggregate|aggregation)\b",
    r"\b(how\s+many|how\s+much|what\s+was\s+the\s+revenue)\b",
    r"\b(trend|month[- ]over[- ]month|year[- ]over[- ]year)\b",
    r"\b(tong|tong cong|trung binh|binh quan|trung vi|dem|so luong)\b",
    r"\b(bao nhieu|nhieu nhat|it nhat|cao nhat|thap nhat)\b",
    r"\b(nhom theo|phan nhom|tong hop|thong ke|xu huong)\b",
    r"\b(doanh thu theo|chi phi theo|so sanh theo)\b",
)


def _normalize_query(query: str) -> str:
    """Case-fold and remove diacritics for Vietnamese/English keyword matching."""
    folded = unicodedata.normalize("NFKD", query.casefold())
    without_marks = "".join(
        character for character in folded if not unicodedata.combining(character)
    )
    return without_marks.replace("đ", "d")


def route_query(query: str) -> QueryIntent:
    """Route obvious aggregate questions to SQL; default safely to semantic RAG.

    This lightweight first-pass router intentionally defaults ambiguous questions
    to semantic retrieval. It does not generate or execute SQL.
    """
    normalized = _normalize_query(query).strip()
    if not normalized:
        raise ValueError("query must not be empty")
    if any(re.search(pattern, normalized) for pattern in _ANALYTICAL_PATTERNS):
        return QueryIntent.ANALYTICAL
    return QueryIntent.SEMANTIC
