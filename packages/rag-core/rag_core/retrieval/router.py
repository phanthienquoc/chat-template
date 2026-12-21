"""Deterministic first-pass semantic vs analytical query routing."""

from __future__ import annotations

import re
from enum import StrEnum


class QueryIntent(StrEnum):
    SEMANTIC = "semantic"
    ANALYTICAL = "analytical"


_ANALYTICAL_PATTERNS = (
    r"\b(sum|total|average|avg|mean|median|count|minimum|min|max|maximum)\b",
    r"\b(group\s+by|break\s+down|aggregate|aggregation)\b",
    r"\b(how\s+many|how\s+much|what\s+was\s+the\s+revenue)\b",
    r"\b(trend|month[- ]over[- ]month|year[- ]over[- ]year)\b",
)


def route_query(query: str) -> QueryIntent:
    """Route obvious aggregate questions to SQL; default safely to semantic RAG."""
    normalized = query.strip().casefold()
    if not normalized:
        raise ValueError("query must not be empty")
    if any(re.search(pattern, normalized) for pattern in _ANALYTICAL_PATTERNS):
        return QueryIntent.ANALYTICAL
    return QueryIntent.SEMANTIC
