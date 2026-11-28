"""The Qdrant payload filter selects exactly the chunks the rule-based filters allow.

Runs on the real corpus (data/processed, built by the parsers) with random vectors in
an in-memory Qdrant: no model, no files written. Skipped if the corpus is not built.
"""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import evaluate as E  # noqa: E402
import retrieval as R  # noqa: E402


class FakeDense:
    def __init__(self, n):
        import numpy as np
        rng = np.random.default_rng(0)
        v = rng.normal(size=(n, 8)).astype("float32")
        self.emb = v / np.linalg.norm(v, axis=1, keepdims=True)
        self.key = "test"

    def encode_query(self, text):
        return self.emb[0]


class QdrantFilterParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.chunks = R.load_chunks()
        except FileNotFoundError:
            raise unittest.SkipTest("corpus not built (run the parsers)")
        import vector_store as V
        cls.V = V
        cls.store = V.QdrantStore(cls.chunks, FakeDense(len(cls.chunks)), path=":memory:")

    def selected(self, q_filter):
        ids, offset = set(), None
        while True:
            pts, offset = self.store.client.scroll(self.store.collection, scroll_filter=q_filter, limit=256,
                                                   offset=offset, with_payload=["chunk_id"])
            ids |= {p.payload["chunk_id"] for p in pts}
            if offset is None:
                return ids

    def test_filter_equals_allowed_ids(self):
        cases = [(None, None), ("2023-10", None), ("2023-10", False), ("2022-10", True), ("2025-10", None)]
        for as_of in (date(2026, 11, 24), date(2028, 4, 1)):
            for enrolled, switched in cases:
                for program in (None, "msc_cl"):
                    q = {"enrollment_date": enrolled, "switched_to_new_po": switched}
                    with self.subTest(enrolled=enrolled, switched=switched, program=program, as_of=as_of):
                        expected = E.allowed_ids(q, self.chunks, as_of, True, program)
                        got = self.selected(self.V.qdrant_filter(q, as_of, program))
                        self.assertEqual(got, expected)

    def test_search_respects_the_filter(self):
        q = {"enrollment_date": "2023-10", "switched_to_new_po": None}
        allowed = E.allowed_ids(q, self.chunks, date(2026, 11, 24), True, "msc_cl")
        top = self.store.search("x", k=20, q_filter=self.V.qdrant_filter(q, date(2026, 11, 24), "msc_cl"))
        self.assertEqual(len(top), 20)
        self.assertTrue({c for c, _ in top} <= allowed)


if __name__ == "__main__":
    unittest.main()
