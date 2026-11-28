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

    def __init__(self, chunks: list[dict], batch_size: int = 16, fp16: bool = False):
        import numpy as np
        from sentence_transformers import SentenceTransformer

        self.np = np
        self.ids = [c["chunk_id"] for c in chunks]
        self._queries: dict[str, object] = {}
        texts = [chunk_text(c) for c in chunks]
        self.model = SentenceTransformer(self.MODEL)
        self.fp16 = fp16
        key = hashlib.sha256("\x00".join(texts).encode()).hexdigest()[:16]
        self.key = key                      # identifies the corpus version (used by the Qdrant collection name)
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
        # fp16: queries only (the chunk embeddings above are fp32 and cached), half the memory;
        # the agent uses it so BGE-M3 and the reranker fit together on an 8 GB machine
        if fp16 and self.model.device.type in ("mps", "cuda"):
            self.model.half()

    def encode_query(self, query: str):
        """Query vectors are kept, so the model can be unloaded once every query is seen."""
        if query not in self._queries:
            if self.model is None:
                raise RuntimeError("BGE-M3 was unloaded; this query was not encoded before")
            self._queries[query] = self.model.encode([query], normalize_embeddings=True,
                                                     convert_to_numpy=True)[0]
        return self._queries[query]

    def unload(self) -> None:
        """Free the model (≈2.3 GB): on an 8 GB machine BGE-M3 and the reranker together swap."""
        free_model(self)

    def search(self, query: str, k: int = 5, allowed: set[str] | None = None):
        scores = self.emb @ self.encode_query(query)
        order = self.np.argsort(-scores)
        out = []
        for i in order:
            if allowed is None or self.ids[i] in allowed:
                out.append((self.ids[i], float(scores[i])))
                if len(out) == k:
                    break
        return out


def free_model(obj) -> None:
    import gc

    obj.model = None
    gc.collect()
    try:
        import torch
        if torch.backends.mps.is_available():
            torch.mps.empty_cache()
    except ImportError:
        pass


class Reranker:
    """Cross-encoder (BAAI/bge-reranker-v2-m3, multilingual) over the first `depth`
    hits of a first-stage retriever. Same search() interface.

    depth = 20 was fixed before any reranker result: in the first test run, gold
    that BGE-M3 missed in the top 5 sat at ranks 6-20 for 39 pairs.
    The model self-tests on load (finite scores, easy cross-lingual pairs ranked
    right): in AVeriTeC a cross-encoder returned NaN here and silently did nothing.
    It runs in float16 on a GPU / MPS (half the memory), and scores are cached on
    disk by (model, query, passage), so re-runs and the open / filtered settings
    reuse them.
    """
    name = "rerank"
    MODEL = "BAAI/bge-reranker-v2-m3"
    # (query, relevant passage, irrelevant passage)
    SELF_TEST = [
        ("挂科了能补考几次？",
         "Nicht bestandene Prüfungsleistungen können einmal wiederholt werden.",
         "Die Regelstudienzeit beträgt vier Semester."),
        ("How long is the standard period of study?",
         "Die Regelstudienzeit beträgt vier Semester.",
         "Für die Anrechnung von Prüfungsleistungen ist der Prüfungsausschuss zuständig."),
    ]

    def __init__(self, first, chunks: list[dict], depth: int = 20, max_length: int = 512,
                 cache: Path | None = CACHE / "rerank_bge-reranker-v2-m3.jsonl"):
        import numpy as np
        from sentence_transformers import CrossEncoder

        self.np, self.first, self.depth = np, first, depth
        self.text = {c["chunk_id"]: chunk_text(c) for c in chunks}
        self.model = CrossEncoder(self.MODEL, max_length=max_length)
        if self.model.model.device.type in ("mps", "cuda"):
            self.model.model.half()
        self.cache_path, self.cache = cache, {}
        if cache and cache.exists():
            with cache.open(encoding="utf-8") as f:
                self.cache = {r["key"]: r["score"] for r in map(json.loads, f)}
        self.self_test()

    def key(self, query: str, text: str) -> str:
        return hashlib.sha256(f"{self.MODEL}\x00{query}\x00{text}".encode()).hexdigest()[:20]

    def scores(self, query: str, texts: list[str]):
        keys = [self.key(query, t) for t in texts]
        todo = [i for i, k in enumerate(keys) if k not in self.cache]
        if todo:
            new = self.np.asarray(self.model.predict([(query, texts[i]) for i in todo], batch_size=4,
                                                     show_progress_bar=False), dtype=float)
            if not self.np.isfinite(new).all():
                raise RuntimeError(f"{self.MODEL} produced non-finite scores")
            for i, score in zip(todo, new.tolist()):
                self.cache[keys[i]] = score
            if self.cache_path:
                self.cache_path.parent.mkdir(parents=True, exist_ok=True)
                with self.cache_path.open("a", encoding="utf-8") as f:
                    for i in todo:
                        f.write(json.dumps({"key": keys[i], "score": self.cache[keys[i]]}) + "\n")
        return self.np.asarray([self.cache[k] for k in keys])

    def self_test(self) -> None:
        for query, good, bad in self.SELF_TEST:
            s = self.np.asarray(self.model.predict([(query, good), (query, bad)], show_progress_bar=False),
                                dtype=float)   # never from the cache: this tests the loaded model
            if not self.np.isfinite(s).all():
                raise RuntimeError(f"{self.MODEL} produced non-finite scores in the self-test")
            if not s[0] > s[1]:
                raise RuntimeError(f"reranker self-test failed on {query!r}: {s.tolist()}")

    def search(self, query: str, k: int = 5, allowed: set[str] | None = None, original: str | None = None,
               score_query: str | None = None):
        """Candidates from the first stage (with `original` or `query`); scored with
        `score_query` if given, e.g. the German translation of the question."""
        cands = [cid for cid, _ in self.first.search(original or query, k=self.depth, allowed=allowed)]
        if not cands:
            return []
        s = self.scores(score_query or original or query, [self.text[c] for c in cands])
        order = sorted(zip(cands, s.tolist()), key=lambda x: -x[1])
        return order[:k]


# Source tiers (W5). Rule fixed on 2026-11-28 before any result with it: among the
# top 5 at most 1, among the top 10 at most 2 passages that are not binding regulation
# (exam-office page, student guide). Error analysis had shown the guide / FAQ ranked
# first for 43 % of the misses; the guide is not removed, because source-conflict
# questions need it. No parameter was tuned.
TIER_CAPS = ((5, 1), (10, 2))


def tier_cap(ranking: list[str], is_regulation, caps=TIER_CAPS) -> list[str]:
    """Stable re-ranking: lower-tier passages beyond the caps move down behind
    regulation passages; their order among themselves is kept. If too few
    regulation passages are left, the remaining ones fill up as before."""
    out, rest = [], list(ranking)
    while rest:
        pos = len(out) + 1
        lower = sum(not is_regulation(c) for c in out)
        room = all(lower + 1 <= cap for n, cap in caps if pos <= n)
        pick = next((c for c in rest if room or is_regulation(c)), rest[0])
        rest.remove(pick)
        out.append(pick)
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
