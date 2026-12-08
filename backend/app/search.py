"""Hybrid retrieval: BM25 plus LSA vector embeddings (TF-IDF + truncated SVD), fused by rank.

LSA vectors are learned from the indexed repository itself. They are not a pretrained neural model.
"""

import math
import re
from collections import Counter

import numpy as np

_WORD = re.compile(r"[A-Za-z][A-Za-z0-9]*|[0-9]+")
_CAMEL = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|[0-9]+")
STOPWORDS = frozenset(
    "a an and are as at be by do does for from how in is it of on or that the this to we what "
    "where which who why with when can".split()
)


def _stem(word: str) -> str:
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


def tokenize(text: str) -> list[str]:
    tokens = []
    for word in _WORD.findall(text):
        parts = _CAMEL.findall(word) or [word]
        for part in parts:
            lowered = part.lower()
            if lowered not in STOPWORDS and len(lowered) > 1:
                tokens.append(_stem(lowered))
    return tokens


def _top_directions(matrix: np.ndarray, k: int) -> np.ndarray:
    """Randomized truncated SVD: cost grows with k, not with the full rank of a large repository."""
    sample = np.random.default_rng(0).standard_normal((matrix.shape[1], min(k + 10, *matrix.shape)))
    basis, _ = np.linalg.qr(matrix @ sample.astype(np.float32))
    for _ in range(3):  # power iterations sharpen the leading directions
        basis, _ = np.linalg.qr(matrix @ (matrix.T @ basis))
    _, _, vt = np.linalg.svd(basis.T @ matrix, full_matrices=False)
    return vt[:k].T


class SearchIndex:
    def __init__(self, chunks: list[dict], dimensions: int = 128):
        self.chunks = chunks
        # Path and symbol names are repeated so that they weigh more than body text.
        docs = [tokenize(f"{c['path']} {c['symbol']} {c['path']} {c['symbol']} {c['text']}") for c in chunks]
        self.counts = [Counter(d) for d in docs]
        self.lengths = np.array([len(d) for d in docs], dtype=np.float64)
        self.average = float(self.lengths.mean()) if docs else 0.0
        frequency = Counter(term for counts in self.counts for term in counts)
        total = len(docs)
        self.idf = {t: math.log(1 + (total - n + 0.5) / (n + 0.5)) for t, n in frequency.items()}
        vocabulary = [t for t, _ in frequency.most_common(6000)]
        self.columns = {t: i for i, t in enumerate(vocabulary)}
        matrix = np.array([self._tfidf(c) for c in self.counts], dtype=np.float32)
        matrix = matrix.reshape(total, len(vocabulary))
        if total > 1 and vocabulary:
            self.projection = _top_directions(matrix, dimensions)
        else:
            self.projection = np.eye(len(vocabulary), dtype=np.float32)
        self.vectors = self._normalise(matrix @ self.projection)

    def _tfidf(self, counts: Counter) -> np.ndarray:
        row = np.zeros(len(self.columns), dtype=np.float32)
        for term, count in counts.items():
            column = self.columns.get(term)
            if column is not None:
                row[column] = (1 + math.log(count)) * self.idf[term]
        norm = np.linalg.norm(row)
        return row / norm if norm else row

    @staticmethod
    def _normalise(matrix: np.ndarray) -> np.ndarray:
        norms = np.linalg.norm(matrix, axis=-1, keepdims=True)
        return matrix / np.where(norms == 0, 1, norms)

    def bm25(self, terms: list[str], k1: float = 1.4, b: float = 0.75) -> np.ndarray:
        scores = np.zeros(len(self.chunks))
        for i, counts in enumerate(self.counts):
            for term in terms:
                tf = counts.get(term, 0)
                if tf:
                    length = k1 * (1 - b + b * self.lengths[i] / self.average)
                    scores[i] += self.idf[term] * tf * (k1 + 1) / (tf + length)
        return scores

    def vector(self, terms: list[str]) -> np.ndarray:
        query = self._normalise(self._tfidf(Counter(terms)) @ self.projection)
        return self.vectors @ query

    def search(self, query: str, limit: int = 8, mode: str = "hybrid") -> list[dict]:
        terms = tokenize(query)
        if not terms or not self.chunks:
            return []
        rankings = []
        if mode in ("bm25", "hybrid"):
            rankings.append(self.bm25(terms))
        if mode in ("vector", "hybrid"):
            rankings.append(self.vector(terms))
        fused = np.zeros(len(self.chunks))
        for scores in rankings:  # reciprocal rank fusion
            for rank, i in enumerate(np.argsort(-scores, kind="stable")):
                if scores[i] > 1e-6:
                    fused[i] += 1 / (60 + rank)
        order = np.argsort(-fused, kind="stable")[:limit]
        return [{**self.chunks[i], "score": round(float(fused[i]), 5)} for i in order if fused[i] > 0]
