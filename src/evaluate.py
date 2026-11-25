"""Retrieval evaluation: Recall@k per question language, source and type.

    python src/evaluate.py run data/eval/examples.jsonl --retriever bm25
    python src/evaluate.py run data/eval/examples.jsonl --retriever bm25 --query glossary
    python src/evaluate.py run data/eval/examples.jsonl --retriever rrf --query glossary
    python src/evaluate.py compare results/A.jsonl results/B.jsonl     # McNemar per language

A question is a hit if its gold chunks are in the top k: any of them for
gold_match "any", all of them for "all". Refusal questions have no gold and are
left out of Recall (they are scored later, on answers).

By default the version filter is on (plan rule 1): the CL PO version that does
not apply to the student is removed before ranking (src/versions.py).

--program msc_cl adds a program filter: documents of other programs (the
distractor POs) are removed before ranking, keeping the program's own documents
and those for all programs (exam-office page). A real assistant knows which
program its user is in. Off by default: the open corpus is the baseline setting,
and the program filter was added after the first test run showed distractor POs
filling 42 % of BGE-M3's top-5 slots, so both settings are reported.

Gold labels must be fixed before anyone looks at retrieval output, so `run`
refuses a file that still contains unreviewed drafts (notes "not yet reviewed")
unless --allow-drafts is given. Reported numbers are on the test split: the
dev questions in data/eval/dev_split.json (drawn once, before any result was
seen) are left out unless --split dev or all is given; examples.jsonl has no
split. Per-question results go to results/*.jsonl and
are what `compare` reads.

--query picks the text the lexical side searches with:
  original  the question as asked (zh / en / de)
  plain     its German translation        (src/translate.py, cached)
  glossary  its glossary-aware translation (src/translate.py, cached)
With --retriever rrf, BM25 searches with the --query text and BGE-M3 with the
original question (it is multilingual), and the two rankings are fused (RRF).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from datetime import date
from functools import lru_cache
from pathlib import Path

from eval_questions import default_question_files, is_private
from retrieval import BM25, RETRIEVERS, BgeM3, load_chunks, rrf
from versions import chunk_allowed, get_applicable_po

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
DEV_SPLIT = ROOT / "data" / "eval" / "dev_split.json"
# The version rules (PO 2017 applies until 2028-03-31) depend on the date, so the
# evaluation runs "as of" a fixed day: the day the set was frozen. Override with --as-of.
EVAL_AS_OF = date(2026, 11, 24)


def select_split(questions: list[dict], split: str, dev_qids: set[str]) -> list[dict]:
    if split == "all" or not dev_qids:
        return questions
    keep_dev = split == "dev"
    return [q for q in questions if (q["qid"] in dev_qids) == keep_dev]
DRAFT_MARK = "not yet reviewed"


def load_questions(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def is_hit(top_ids: list[str], gold: list[str], gold_match: str) -> bool:
    found = [g in top_ids for g in gold]
    return all(found) if gold_match == "all" else any(found)


@lru_cache(maxsize=1)
def doc_programs() -> dict[str, str]:
    """doc_id -> program ('msc_cl', 'bsc_cl', …, or 'all'), from data/sources.json."""
    docs = json.loads((ROOT / "data" / "sources.json").read_text(encoding="utf-8"))["documents"]
    return {d["doc_id"]: d["program"] for d in docs}


def program_allowed(chunk: dict, program: str, programs: dict[str, str]) -> bool:
    """Program filter: keep the program's own documents and those for all programs."""
    return programs.get(chunk["doc_id"]) in (program, "all")


def allowed_ids(q: dict, chunks: list[dict], as_of: date, version_filter: bool = True,
                program: str | None = None) -> set[str] | None:
    if not version_filter and program is None:
        return None
    po = get_applicable_po(q["enrollment_date"], q["switched_to_new_po"], as_of).doc_id
    programs = doc_programs() if program else {}
    return {c["chunk_id"] for c in chunks
            if (not version_filter or chunk_allowed(c, po))
            and (program is None or program_allowed(c, program, programs))}


QUERIES = ("original", "plain", "glossary")
RRF_DEPTH = 50  # how deep each ranking goes into the fusion


class Fused:
    """BM25 on the (translated) query + BGE-M3 on the original question, fused with RRF."""

    def __init__(self, bm25, dense):
        self.bm25, self.dense = bm25, dense

    def search(self, query: str, k: int = 5, allowed=None, original: str | None = None):
        lex = [cid for cid, _ in self.bm25.search(query, k=RRF_DEPTH, allowed=allowed)]
        den = [cid for cid, _ in self.dense.search(original or query, k=RRF_DEPTH, allowed=allowed)]
        return rrf([lex, den])[:k]


def run(questions: list[dict], retriever, chunks: list[dict], k: int,
        version_filter: bool, as_of: date, queries: dict | None = None,
        program: str | None = None) -> list[dict]:
    """queries: {(qid, lang): text} to search with instead of the question text.
    program: restrict to that program's documents (program filter), None = open corpus."""
    rows = []
    for q in questions:
        if q["type"] == "refusal":
            continue
        allowed = allowed_ids(q, chunks, as_of, version_filter, program)
        query = queries[(q["qid"], q["lang"])] if queries else q["text"]
        if isinstance(retriever, Fused):
            top = retriever.search(query, k=k, allowed=allowed, original=q["text"])
        else:
            top = retriever.search(query, k=k, allowed=allowed)
        top_ids = [cid for cid, _ in top]
        rows.append({"qid": q["qid"], "lang": q["lang"], "source": q["source"], "type": q["type"],
                     "hit": is_hit(top_ids, q["gold_chunk_ids"], q["gold_match"]),
                     # private (WhatsApp) question text never goes into results/
                     "query": None if is_private(q) else query,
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
    r.add_argument("questions", type=Path, nargs="*",
                   help="question files (default: public file + private WhatsApp file if present)")
    r.add_argument("--retriever", choices=sorted(RETRIEVERS) + ["rrf"], default="bm25")
    r.add_argument("--query", choices=QUERIES, default="original")
    r.add_argument("--k", type=int, default=5)
    r.add_argument("--no-version-filter", action="store_true")
    r.add_argument("--program", default=None, help="program filter, e.g. msc_cl (default: open corpus)")
    r.add_argument("--as-of", default=None, help="date for the version rules (default EVAL_AS_OF, the freeze date)")
    r.add_argument("--allow-drafts", action="store_true")
    r.add_argument("--split", choices=["test", "dev", "all"], default="test",
                   help="test = everything except data/eval/dev_split.json (default)")
    r.add_argument("--out", type=Path, default=None)
    c = sub.add_parser("compare")
    c.add_argument("a", type=Path)
    c.add_argument("b", type=Path)
    args = p.parse_args(argv)

    if args.cmd == "compare":
        print(compare(load_questions(args.a), load_questions(args.b)))
        return 0

    paths = args.questions or default_question_files()
    questions = [q for p in paths for q in load_questions(p)]
    dev_qids = set(json.loads(DEV_SPLIT.read_text(encoding="utf-8"))["dev"]) if DEV_SPLIT.exists() else set()
    questions = select_split(questions, args.split, dev_qids)
    drafts = sum(DRAFT_MARK in (q.get("notes") or "") for q in questions)
    if drafts and not args.allow_drafts:
        print(f"{drafts} question(s) are unreviewed drafts. Freeze the gold labels first "
              f"(or pass --allow-drafts to test the pipeline only).", file=sys.stderr)
        return 1

    as_of = date.fromisoformat(args.as_of) if args.as_of else EVAL_AS_OF
    chunks = load_chunks()
    queries = None
    if args.query != "original":
        from llm import DEFAULT_DEPLOYMENT, load_env
        from translate import load_translations
        deployment = load_env().get("AZURE_OPENAI_DEPLOYMENT", DEFAULT_DEPLOYMENT)
        queries = load_translations(deployment, args.query, questions)
    if args.retriever == "rrf":
        retriever = Fused(BM25(chunks), BgeM3(chunks))
    else:
        retriever = RETRIEVERS[args.retriever](chunks)
    rows = run(questions, retriever, chunks, args.k, not args.no_version_filter, as_of, queries, args.program)

    stem = paths[0].stem + ("+private" if any(is_private(q) for q in questions) else "")
    if dev_qids and paths[0].name != "examples.jsonl":
        stem += f"_{args.split}"
    tag = (f"{stem}_{args.retriever}_{args.query}_k{args.k}"
           + ("_nofilter" if args.no_version_filter else "") + (f"_{args.program}" if args.program else ""))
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
