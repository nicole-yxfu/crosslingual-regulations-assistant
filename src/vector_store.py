"""Qdrant as the vector store for BGE-M3 (W5), embedded: a local folder, no server.

    python scripts/check_qdrant.py          # every question: Qdrant top 20 == brute force top 20

The rule-based filters become payload filters, evaluated inside the database:

  program filter   payload `program` is the student's program or "all"
  version filter   the CL PO version that does not apply is excluded, except PO 2024
                   § 30 (the transition rules), which stays for everyone

`qdrant_filter` must select exactly the chunks that `evaluate.allowed_ids` allows;
tests/test_vector_store.py checks that on the real corpus without the model.
Search uses exact scoring, so results are identical to BgeM3.search (checked: 348 of
348 questions, same top 20 in the same order). The embedded mode searches
exhaustively and ignores payload indexes; HNSW and indexes only matter on a server.
At 561 chunks numpy is faster (0.25 ms vs. 8 ms per query): Qdrant is here for the
filters as data and for growth, not for speed.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from versions import CL_PO_VERSIONS, PO_2024, TRANSITION_SECTION, get_applicable_po

ROOT = Path(__file__).resolve().parent.parent
QDRANT_PATH = ROOT / "data" / "processed" / "qdrant"


def payload(chunk: dict, programs: dict[str, str]) -> dict:
    return {"chunk_id": chunk["chunk_id"], "doc_id": chunk["doc_id"], "program": programs.get(chunk["doc_id"]),
            "source_tier": chunk.get("source_tier"),
            "transition": chunk["doc_id"] == PO_2024
            and (chunk.get("paragraph") or "").replace(" ", "") == TRANSITION_SECTION}


def qdrant_filter(q: dict, as_of: date, program: str | None = None, version_filter: bool = True):
    """The version (and program) filter for one question as a Qdrant filter."""
    from qdrant_client import models as m

    must, must_not = [], []
    if program:
        must.append(m.FieldCondition(key="program", match=m.MatchAny(any=[program, "all"])))
    if version_filter:
        applicable = get_applicable_po(q["enrollment_date"], q["switched_to_new_po"], as_of).doc_id
        for other in (d for d in CL_PO_VERSIONS if d != applicable):
            must_not.append(m.Filter(must=[m.FieldCondition(key="doc_id", match=m.MatchValue(value=other)),
                                           m.FieldCondition(key="transition", match=m.MatchValue(value=False))]))
    return m.Filter(must=must or None, must_not=must_not or None)


class QdrantStore:
    """BGE-M3 vectors in a Qdrant collection; search(query, k, q_filter) like BgeM3.search."""
    name = "qdrant"

    def __init__(self, chunks: list[dict], dense, path: Path | str = QDRANT_PATH, exact: bool = True):
        from qdrant_client import QdrantClient
        from qdrant_client import models as m

        from evaluate import doc_programs

        self.m, self.dense, self.exact = m, dense, exact
        self.client = QdrantClient(location=":memory:") if path == ":memory:" else QdrantClient(path=str(path))
        # the embedding cache key changes when the corpus is re-parsed: one collection per corpus version
        self.collection = f"bge_m3_{dense.key}"
        if not self.client.collection_exists(self.collection):
            self.client.create_collection(self.collection, vectors_config=m.VectorParams(
                size=dense.emb.shape[1], distance=m.Distance.COSINE))
            programs = doc_programs()
            points = [m.PointStruct(id=i, vector=dense.emb[i].tolist(), payload=payload(c, programs))
                      for i, c in enumerate(chunks)]
            for start in range(0, len(points), 256):
                self.client.upsert(self.collection, points[start:start + 256])
            # payload indexes matter on a Qdrant server; the embedded mode ignores them (and warns)
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                for field, schema in (("doc_id", m.PayloadSchemaType.KEYWORD),
                                      ("program", m.PayloadSchemaType.KEYWORD),
                                      ("transition", m.PayloadSchemaType.BOOL)):
                    self.client.create_payload_index(self.collection, field, schema)

    def search(self, query: str, k: int = 5, q_filter=None, exact: bool | None = None):
        vec = self.dense.encode_query(query)
        res = self.client.query_points(
            self.collection, query=vec.tolist(), query_filter=q_filter, limit=k, with_payload=["chunk_id"],
            search_params=self.m.SearchParams(exact=self.exact if exact is None else exact))
        return [(p.payload["chunk_id"], float(p.score)) for p in res.points]
