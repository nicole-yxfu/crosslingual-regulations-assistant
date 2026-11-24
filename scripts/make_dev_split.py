"""Draw the development split once, before any retrieval result is looked at.

    python scripts/make_dev_split.py            # -> data/eval/dev_split.json (refuses to overwrite)

The dev questions are only for tuning (refusal threshold, prompts); every
reported number is on the remaining test questions. Stratified by (type, source)
so the dev set has the same mix as the whole set; the per-stratum sizes come from
largest-remainder rounding of n * DEV_SIZE / total. Fixed seed, so the draw can
be repeated and checked. Only qids are written (no question text), so the file
can be public even though some qids belong to the private WhatsApp questions.
"""

from __future__ import annotations

import json
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from eval_questions import default_question_files  # noqa: E402

SPLIT = ROOT / "data" / "eval" / "dev_split.json"
SEED = 20261124
DEV_SIZE = 12


def strata(questions: list[dict]) -> dict[tuple[str, str], list[str]]:
    groups: dict[tuple[str, str], set[str]] = defaultdict(set)
    for q in questions:
        groups[(q["type"], q["source"])].add(q["qid"])
    return {k: sorted(v) for k, v in sorted(groups.items())}


def allocate(sizes: dict, total_dev: int) -> dict:
    """Largest-remainder rounding of each stratum's proportional share."""
    total = sum(sizes.values())
    exact = {k: n * total_dev / total for k, n in sizes.items()}
    alloc = {k: int(v) for k, v in exact.items()}
    for k in sorted(exact, key=lambda k: (exact[k] - alloc[k], k), reverse=True)[: total_dev - sum(alloc.values())]:
        alloc[k] += 1
    return alloc


def draw(questions: list[dict], seed: int = SEED, size: int = DEV_SIZE) -> list[str]:
    groups = strata(questions)
    alloc = allocate({k: len(v) for k, v in groups.items()}, size)
    rng = random.Random(seed)
    return sorted(q for k, qids in groups.items() for q in rng.sample(qids, alloc[k]))


def main() -> int:
    if SPLIT.exists():
        raise SystemExit(f"{SPLIT.relative_to(ROOT)} exists: the dev split is drawn once and never redrawn")
    questions = [json.loads(line) for p in default_question_files()
                 for line in p.open(encoding="utf-8") if line.strip()]
    dev = draw(questions)
    by_stratum = {f"{t}/{s}": sum(q in dev for q in qids) for (t, s), qids in strata(questions).items()}
    SPLIT.write_text(json.dumps({"seed": SEED, "size": len(dev), "method": "stratified by type and source, "
                                 "largest-remainder allocation", "dev": dev, "per_stratum": by_stratum},
                                ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(dev)} dev questions -> {SPLIT.relative_to(ROOT)}: {dev}")
    print(by_stratum)
    return 0


if __name__ == "__main__":
    sys.exit(main())
