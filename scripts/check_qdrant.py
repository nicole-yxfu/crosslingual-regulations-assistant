"""Qdrant (exact search + payload filter) must return what brute force returns.

    python scripts/check_qdrant.py

For every question of the evaluation set (all splits, all types, as asked): BGE-M3
top 20 by brute force with `allowed_ids` vs. Qdrant with `qdrant_filter`. Reports
identical rankings, and how close approximate HNSW search comes (overlap@20).
Builds data/processed/qdrant/ (gitignored) on the first run.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import evaluate as E  # noqa: E402
from eval_questions import default_question_files  # noqa: E402
from retrieval import BgeM3, load_chunks  # noqa: E402
from vector_store import QdrantStore, qdrant_filter  # noqa: E402

K, PROGRAM = 20, "msc_cl"


def main() -> int:
    questions = [q for p in default_question_files() for q in E.load_questions(p)]
    chunks = load_chunks()
    dense = BgeM3(chunks)
    store = QdrantStore(chunks, dense)
    same_ids = same_order = 0
    overlap, max_diff, t_brute, t_exact, t_hnsw = [], 0.0, 0.0, 0.0, 0.0
    for q in questions:
        dense.encode_query(q["text"])                       # encode once, outside the timings
        t = time.perf_counter()
        brute = dense.search(q["text"], k=K, allowed=E.allowed_ids(q, chunks, E.EVAL_AS_OF, True, PROGRAM))
        t_brute += time.perf_counter() - t
        f = qdrant_filter(q, E.EVAL_AS_OF, PROGRAM)
        t = time.perf_counter()
        exact = store.search(q["text"], k=K, q_filter=f)
        t_exact += time.perf_counter() - t
        t = time.perf_counter()
        hnsw = store.search(q["text"], k=K, q_filter=f, exact=False)
        t_hnsw += time.perf_counter() - t
        same_ids += {c for c, _ in brute} == {c for c, _ in exact}
        same_order += [c for c, _ in brute] == [c for c, _ in exact]
        max_diff = max(max_diff, max(abs(a[1] - b[1]) for a, b in zip(brute, exact)))
        overlap.append(len({c for c, _ in brute} & {c for c, _ in hnsw}) / K)
    n = len(questions)
    print(f"{n} questions, top {K}, program filter {PROGRAM}")
    print(f"exact Qdrant vs brute force: same ids {same_ids}/{n}, same order {same_order}/{n}, "
          f"max score difference {max_diff:.2e}")
    print(f"HNSW vs brute force: mean overlap@{K} {sum(overlap) / n:.3f}, min {min(overlap):.2f}")
    print(f"time per query (ms): brute force {1000 * t_brute / n:.2f} (incl. filter), "
          f"Qdrant exact {1000 * t_exact / n:.2f}, HNSW {1000 * t_hnsw / n:.2f}")
    return 0 if same_ids == n else 1


if __name__ == "__main__":
    sys.exit(main())
