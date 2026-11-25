"""Draw the development split once, before any retrieval result is looked at.

    python scripts/make_dev_split.py            # -> data/eval/dev_split.json (refuses to overwrite)

The dev questions are only for tuning (refusal threshold, prompts); every
reported number is on the remaining test questions. Fixed seed, so the draw can
be repeated and checked. Only qids are written (no question text), so the file
can be public even though some qids belong to the private WhatsApp questions.

Grouped by gold chunk: questions that share a gold chunk form one cluster, and a
whole cluster goes to dev or to test, never split, so tuning on dev never sees a
test question's evidence. Clusters larger than MAX_CLUSTER stay in test (they are
the frequent topics the test set must cover); at most MAX_REFUSALS refusal
questions (no gold, each its own cluster) go to dev.

History: v1 was first drawn stratified by (type, source) without grouping; four
reviewers pointed out that 9 dev questions shared gold chunks with test
questions. It was redrawn grouped on 2026-11-24, before any result on the
evaluation set had been computed (--redraw).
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
MAX_CLUSTER = 3
MAX_REFUSALS = 2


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
    """Stratified draw without grouping (the first v1 split; kept for the tests)."""
    groups = strata(questions)
    alloc = allocate({k: len(v) for k, v in groups.items()}, size)
    rng = random.Random(seed)
    return sorted(q for k, qids in groups.items() for q in rng.sample(qids, alloc[k]))


def clusters(questions: list[dict]) -> list[list[str]]:
    """Connected components of 'shares a gold chunk' (union-find over qids)."""
    gold: dict[str, set[str]] = defaultdict(set)
    for q in questions:
        gold[q["qid"]].update(q["gold_chunk_ids"])
    parent = {qid: qid for qid in gold}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    owner: dict[str, str] = {}
    for qid in sorted(gold):
        for chunk in sorted(gold[qid]):
            if chunk in owner:
                parent[find(qid)] = find(owner[chunk])
            else:
                owner[chunk] = qid
    comps: dict[str, list[str]] = defaultdict(list)
    for qid in sorted(gold):
        comps[find(qid)].append(qid)
    return sorted(comps.values())


def draw_grouped(questions: list[dict], seed: int = SEED, size: int = DEV_SIZE) -> list[str]:
    refusal = {q["qid"] for q in questions if q["type"] == "refusal"}
    eligible = [c for c in clusters(questions) if len(c) <= MAX_CLUSTER]
    random.Random(seed).shuffle(eligible)
    dev: list[str] = []
    n_refusal = 0
    for comp in eligible:
        is_refusal = comp[0] in refusal
        if len(dev) + len(comp) > size or (is_refusal and n_refusal >= MAX_REFUSALS):
            continue
        dev += comp
        n_refusal += is_refusal
        if len(dev) == size:
            break
    return sorted(dev)


def main() -> int:
    redraw = "--redraw" in sys.argv
    if SPLIT.exists() and not redraw:
        raise SystemExit(f"{SPLIT.relative_to(ROOT)} exists: the dev split is drawn once. --redraw is only "
                         "allowed before any evaluation result exists, and must be recorded in the docstring")
    questions = [json.loads(line) for p in default_question_files()
                 for line in p.open(encoding="utf-8") if line.strip()]
    dev = draw_grouped(questions)
    test_gold = {g for q in questions if q["qid"] not in dev for g in q["gold_chunk_ids"]}
    shared = sorted({g for q in questions if q["qid"] in dev for g in q["gold_chunk_ids"]} & test_gold)
    assert not shared, f"dev shares gold chunks with test: {shared}"
    by_stratum = {f"{t}/{s}": sum(q in dev for q in qids) for (t, s), qids in strata(questions).items()}
    SPLIT.write_text(json.dumps({"seed": SEED, "size": len(dev),
                                 "method": "grouped by shared gold chunk (whole clusters to dev or test), "
                                           f"clusters of at most {MAX_CLUSTER} questions, "
                                           f"at most {MAX_REFUSALS} refusals",
                                 "redrawn": "2026-11-24, before any evaluation result (was stratified, ungrouped)",
                                 "dev": dev, "per_stratum": by_stratum},
                                ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(dev)} dev questions -> {SPLIT.relative_to(ROOT)}: {dev}")
    print(by_stratum)
    return 0


if __name__ == "__main__":
    sys.exit(main())
