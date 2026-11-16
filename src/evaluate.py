"""Retrieval evaluation: Recall@k per question language, source and type.

    python src/evaluate.py run data/eval/examples.jsonl --retriever bm25
    python src/evaluate.py run data/eval/questions_v1.jsonl --retriever bge_m3
    python src/evaluate.py compare results/A.jsonl results/B.jsonl     # McNemar per language

A question is a hit if its gold chunks are in the top k: any of them for
gold_match "any", all of them for "all". Refusal questions have no gold and are
left out of Recall (they are scored later, on answers).

By default the version filter is on (plan rule 1): the CL PO version that does
not apply to the student is removed before ranking (src/versions.py).

Gold labels must be fixed before anyone looks at retrieval output, so `run`
refuses a file that still contains unreviewed drafts (notes "not yet reviewed")
unless --allow-drafts is given. Per-question results go to results/*.jsonl and
are what `compare` reads.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

from retrieval import RETRIEVERS, load_chunks
from versions import chunk_allowed, get_applicable_po

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
DRAFT_MARK = "not yet reviewed"


def load_questions(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def is_hit(top_ids: list[str], gold: list[str], gold_match: str) -> bool:
    found = [g in top_ids for g in gold]
    return all(found) if gold_match == "all" else any(found)


def allowed_ids(q: dict, chunks: list[dict], as_of: date) -> set[str]:
    po = get_applicable_po(q["enrollment_date"], q["switched_to_new_po"], as_of).doc_id
    return {c["chunk_id"] for c in chunks if chunk_allowed(c, po)}


def run(questions: list[dict], retriever, chunks: list[dict], k: int,
        version_filter: bool, as_of: date) -> list[dict]:
    rows = []
    for q in questions:
        if q["type"] == "refusal":
            continue
        allowed = allowed_ids(q, chunks, as_of) if version_filter else None
        top = retriever.search(q["text"], k=k, allowed=allowed)
        top_ids = [cid for cid, _ in top]
        rows.append({"qid": q["qid"], "lang": q["lang"], "source": q["source"], "type": q["type"],
                     "hit": is_hit(top_ids, q["gold_chunk_ids"], q["gold_match"]),
                     "gold": q["gold_chunk_ids"], "top": top_ids})
    return rows


def breakdown(rows: list[dict]) -> str:
    def line(label: str, sel: list[dict]) -> str:
        n, h = len(sel), sum(r["hit"] for r in sel)
        return f"  {label:<22} {h / n:6.3f}  ({h}/{n})" if n else f"  {label:<22}      –"
    out = [line("all", rows)]
    for key in ("lang", "source", "type"):
        groups = defaultdict(list)
        for r in rows:
            groups[r[key]].append(r)
        out += [line(f"{key}={v}", groups[v]) for v in sorted(groups)]
    return "\n".join(out)


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p-value. b, c = discordant pairs (A only, B only)."""
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def compare(a_rows: list[dict], b_rows: list[dict]) -> str:
    a = {(r["qid"], r["lang"]): r["hit"] for r in a_rows}
    b = {(r["qid"], r["lang"]): r["hit"] for r in b_rows}
    keys = sorted(a.keys() & b.keys())
    out = []
    for lang in ["all"] + sorted({k[1] for k in keys}):
        ks = [k for k in keys if lang == "all" or k[1] == lang]
        only_a = sum(a[k] and not b[k] for k in ks)
        only_b = sum(b[k] and not a[k] for k in ks)
        ra, rb = sum(a[k] for k in ks) / len(ks), sum(b[k] for k in ks) / len(ks)
        out.append(f"  {lang:<4} n={len(ks):<4} A {ra:.3f}  B {rb:.3f}  "
                   f"A-only {only_a:<3} B-only {only_b:<3} p={mcnemar_exact(only_a, only_b):.4f}")
    return "\n".join(out)


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("questions", type=Path)
    r.add_argument("--retriever", choices=sorted(RETRIEVERS), default="bm25")
    r.add_argument("--k", type=int, default=5)
    r.add_argument("--no-version-filter", action="store_true")
    r.add_argument("--as-of", default=None, help="date for the version rules (default today)")
    r.add_argument("--allow-drafts", action="store_true")
    r.add_argument("--out", type=Path, default=None)
    c = sub.add_parser("compare")
    c.add_argument("a", type=Path)
    c.add_argument("b", type=Path)
    args = p.parse_args(argv)

    if args.cmd == "compare":
        print(compare(load_questions(args.a), load_questions(args.b)))
        return 0

    questions = load_questions(args.questions)
    drafts = sum(DRAFT_MARK in (q.get("notes") or "") for q in questions)
    if drafts and not args.allow_drafts:
        print(f"{drafts} question(s) are unreviewed drafts. Freeze the gold labels first "
              f"(or pass --allow-drafts to test the pipeline only).", file=sys.stderr)
        return 1

    as_of = date.fromisoformat(args.as_of) if args.as_of else date.today()
    chunks = load_chunks()
    retriever = RETRIEVERS[args.retriever](chunks)
    rows = run(questions, retriever, chunks, args.k, not args.no_version_filter, as_of)

    tag = f"{args.questions.stem}_{args.retriever}_k{args.k}" + ("_nofilter" if args.no_version_filter else "")
    out = args.out or RESULTS / f"{tag}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"Recall@{args.k}  {tag}  (version filter {'off' if args.no_version_filter else 'on'})")
    print(breakdown(rows))
    print(f"-> {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
