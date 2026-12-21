"""Deterministic sparse lexical vectors for hybrid Pinecone retrieval."""

from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SparseEmbedding:
    indices: tuple[int, ...]
    values: tuple[float, ...]


class HashingSparseEncoder:
    """Stateless feature hashing encoder shared by ingest and query paths."""

    def __init__(self, *, min_token_length: int = 2, dimensions: int = 2**31 - 1) -> None:
        if min_token_length < 1:
            raise ValueError("min_token_length must be positive")
        if dimensions < 1:
            raise ValueError("dimensions must be positive")
        self.min_token_length = min_token_length
        self.dimensions = dimensions

    def encode(self, text: str) -> SparseEmbedding:
        tokens = [
            token
            for token in re.findall(r"[\w]+", text.casefold(), flags=re.UNICODE)
            if len(token) >= self.min_token_length
        ]
        if not tokens:
            return SparseEmbedding(indices=(), values=())
        frequencies = Counter(tokens)
        hashed: dict[int, float] = {}
        for token, frequency in frequencies.items():
            index = int.from_bytes(
                hashlib.sha256(token.encode("utf-8")).digest()[:4], "big"
            ) % self.dimensions
            hashed[index] = hashed.get(index, 0.0) + 1.0 + math.log(frequency)
        norm = math.sqrt(sum(value * value for value in hashed.values()))
        ordered = sorted(hashed.items())
        return SparseEmbedding(
            indices=tuple(index for index, _ in ordered),
            values=tuple(value / norm for _, value in ordered),
        )
