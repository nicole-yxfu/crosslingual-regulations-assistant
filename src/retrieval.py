"""Retrievers over the chunk corpus: BM25 (lexical floor) and BGE-M3 (dense).

Both share one interface:  search(query, k, allowed=None) -> [(chunk_id, score)]
`allowed` is the set of chunk ids that survive the version filter
(versions.chunk_allowed); None means the whole corpus.

BM25 is written out here (about 30 lines) instead of using a library, so every
number it produces can be explained. No stemming, no stopwords: it is the floor.
On German text it can only match Chinese or English questions where they share
literal tokens (numbers, "ECTS", "C@MPUS", course names), which is the point.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROCESSED = ROOT / "data" / "processed"
CACHE = ROOT / "data" / "processed" / "cache"
CORPUS_FILES = ("po_chunks.jsonl", "procedure_chunks.jsonl", "guide_chunks.jsonl")

TOKEN_RE = re.compile(r"\w+", re.UNICODE)


def load_chunks(files=CORPUS_FILES) -> list[dict]:
    chunks = []
    for name in files:
        with (PROCESSED / name).open(encoding="utf-8") as f:
            chunks += [json.loads(line) for line in f]
    return chunks


def chunk_text(c: dict) -> str:
    """What gets indexed: heading + body."""
    return f"{c.get('paragraph_title') or ''}\n{c['text']}".strip()


def tokenize(text: str) -> list[str]:
    return [t for t in TOKEN_RE.findall(text.lower()) if len(t) > 1 or t.isdigit()]


class BM25:
    name = "bm25"

    def __init__(self, chunks: list[dict], k1: float = 1.5, b: float = 0.75):
        self.ids = [c["chunk_id"] for c in chunks]
        self.tf = [Counter(tokenize(chunk_text(c))) for c in chunks]
        self.len = [sum(tf.values()) for tf in self.tf]
        self.avg_len = sum(self.len) / len(self.len)
        df = Counter(t for tf in self.tf for t in tf)
        n = len(chunks)
        self.idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}
        self.k1, self.b = k1, b

    def score(self, query_tokens: list[str], i: int) -> float:
        tf, s = self.tf[i], 0.0
        norm = self.k1 * (1 - self.b + self.b * self.len[i] / self.avg_len)
        for t in query_tokens:
            f = tf.get(t)
            if f:
                s += self.idf[t] * f * (self.k1 + 1) / (f + norm)
        return s

    def search(self, query: str, k: int = 5, allowed: set[str] | None = None):
        q = tokenize(query)
        scored = [(cid, self.score(q, i)) for i, cid in enumerate(self.ids)
                  if allowed is None or cid in allowed]
        scored.sort(key=lambda x: -x[1])
        return scored[:k]


class BgeM3:
    """Dense retrieval with BAAI/bge-m3 (multilingual, so no translation step).

    Chunk embeddings are cached on disk, keyed by a hash of the indexed texts,
    so a re-parse automatically invalidates the cache.
    """
    name = "bge_m3"
    MODEL = "BAAI/bge-m3"

    def __init__(self, chunks: list[dict], batch_size: int = 16):
        import numpy as np
        from sentence_transformers import SentenceTransformer

        self.np = np
        self.ids = [c["chunk_id"] for c in chunks]
        texts = [chunk_text(c) for c in chunks]
        self.model = SentenceTransformer(self.MODEL)
        key = hashlib.sha256("\x00".join(texts).encode()).hexdigest()[:16]
        path = CACHE / f"bge_m3_{key}.npy"
        if path.exists():
            self.emb = np.load(path)
        else:
            self.emb = self.model.encode(texts, batch_size=batch_size, normalize_embeddings=True,
                                         show_progress_bar=True, convert_to_numpy=True)
            CACHE.mkdir(parents=True, exist_ok=True)
            np.save(path, self.emb)
        if not np.isfinite(self.emb).all():  # the AVeriTeC NaN lesson: fail loudly
            raise RuntimeError("BGE-M3 produced non-finite embeddings")

    def search(self, query: str, k: int = 5, allowed: set[str] | None = None):
        q = self.model.encode([query], normalize_embeddings=True, convert_to_numpy=True)[0]
        scores = self.emb @ q
        order = self.np.argsort(-scores)
        out = []
        for i in order:
            if allowed is None or self.ids[i] in allowed:
                out.append((self.ids[i], float(scores[i])))
                if len(out) == k:
                    break
        return out


RETRIEVERS = {"bm25": BM25, "bge_m3": BgeM3}


def rrf(rankings: list[list[str]], k: int = 60) -> list[tuple[str, float]]:
    """Reciprocal Rank Fusion: score(d) = sum over rankings of 1 / (k + rank of d).

    Only ranks are used, never raw scores, so BM25 and cosine scores need no
    normalisation. k = 60 is the value from the original paper (Cormack et al.
    2009), not tuned here.
    """
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, cid in enumerate(ranking, start=1):
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda x: -x[1])
