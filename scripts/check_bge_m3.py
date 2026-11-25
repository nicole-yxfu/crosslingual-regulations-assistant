"""Smoke test for the BGE-M3 dense encoder before it is used for retrieval.

Why this exists: in the AVeriTeC project a cross-encoder silently returned NaN
scores on this machine, which turned reranking into a no-op without any error.
This script fails loudly if the embeddings are not finite / not normalised, or
if a trivially easy cross-lingual pair is not ranked first.

Usage:
    python scripts/check_bge_m3.py            # downloads BAAI/bge-m3 (~2.3 GB) on first run
"""

from __future__ import annotations

import math
import sys
import time

MODEL = "BAAI/bge-m3"

# (query, index of the passage that must rank first)
QUERIES = [
    ("挂科了能补考几次？", 0),
    ("How many semesters does the master take normally?", 1),
    ("Wer entscheidet über die Anrechnung von Prüfungsleistungen?", 2),
]
PASSAGES = [
    # PO M.Sc. CL 2024 § 19 Abs. 2
    "Nicht bestandene oder als nicht bestanden geltende Prüfungsleistungen können einmal wiederholt werden.",
    # § 4 Abs. 1
    "Die Regelstudienzeit beträgt vier Semester. Sie umfasst die Modulprüfungen einschließlich der Masterarbeit.",
    # § 20 Abs. 1
    "Für die Anrechnung von Studien- und Prüfungsleistungen ist die dem Prüfungsausschuss "
    "vorsitzende Person zuständig.",
]


def main() -> int:
    import numpy as np
    import torch
    from sentence_transformers import SentenceTransformer

    device = "mps" if torch.backends.mps.is_available() else "cpu"
    t0 = time.time()
    model = SentenceTransformer(MODEL, device=device)
    print(f"loaded {MODEL} on {device} in {time.time() - t0:.1f}s")

    q = model.encode([x for x, _ in QUERIES], normalize_embeddings=True)
    p = model.encode(PASSAGES, normalize_embeddings=True)
    ok = True

    for name, emb in (("queries", q), ("passages", p)):
        finite = bool(np.isfinite(emb).all())
        norms = np.linalg.norm(emb, axis=1)
        print(f"{name}: shape={emb.shape} finite={finite} norms={np.round(norms, 4).tolist()}")
        if not finite or not np.allclose(norms, 1.0, atol=1e-3):
            ok = False

    scores = q @ p.T
    for (text, want), row in zip(QUERIES, scores):
        got = int(row.argmax())
        mark = "ok " if got == want else "FAIL"
        print(f"  {mark} {text!r}: scores={np.round(row, 3).tolist()} top={got} want={want}")
        if got != want or not all(math.isfinite(float(s)) for s in row):
            ok = False

    print("\nPASS" if ok else "\nFAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
