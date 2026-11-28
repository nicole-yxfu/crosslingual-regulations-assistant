"""Two cheap retrieval checks after the W4 answers (no API calls).

    python scripts/retrieval_checks.py --split test     # -> results/retrieval_checks_test.md
    python scripts/retrieval_checks.py --split dev

1. Depth: Recall@k of the best v0.1 pipeline (version + program filter, BGE-M3
   top 20 -> bge-reranker-v2-m3) for k = 5, 8, 10, 20. Would giving the answer
   model more passages help, especially for multi-step questions?
2. Dense retrieval on the translated question. v0.1 used the German translation
   only for BM25; BGE-M3 always searched with the original question. Here:
     bge_m3 + translation          the glossary translation (cached, committed)
     bge_m3 multi-query (RRF)      original and translation fused
     rerank, union candidates      top 20 of both lists, reranked with the original question
3. Reranker query language: the cross-encoder scores (query, German passage)
   pairs; with the German translation as its query the pair is monolingual.
     rerank by translation         BGE-M3 top 20 (original question), scored with the translation
     rerank by translation, union  union candidates, scored with the translation
4. Source tiers (W5, rule fixed before this run, see retrieval.TIER_CAPS):
     rerank by translation + tier cap   at most 1 non-regulation passage in the top 5, 2 in the top 10

Exploratory: added after the test results were known, so the numbers are not a
pre-registered comparison. Same filters as the main setting.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import evaluate as E  # noqa: E402
from eval_questions import default_question_files  # noqa: E402
from llm import DEFAULT_DEPLOYMENT, load_env  # noqa: E402
from retrieval import BgeM3, Reranker, load_chunks, rrf, tier_cap  # noqa: E402
from translate import load_translations  # noqa: E402

KS = (5, 8, 10, 20)
DEPTH = 20


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--split", choices=["test", "dev"], default="test")
    p.add_argument("--program", default="msc_cl")
    args = p.parse_args(argv)

    questions = [q for path in default_question_files() for q in E.load_questions(path)]
    dev = set(json.loads(E.DEV_SPLIT.read_text(encoding="utf-8"))["dev"])
    questions = [q for q in E.select_split(questions, args.split, dev) if q["type"] != "refusal"]
    deployment = load_env().get("AZURE_OPENAI_DEPLOYMENT", DEFAULT_DEPLOYMENT)
    trans = load_translations(deployment, "glossary", questions)
    chunks = load_chunks()
    allowed = {(q["qid"], q["lang"]): E.allowed_ids(q, chunks, E.EVAL_AS_OF, True, args.program) for q in questions}

    tier = {c["chunk_id"]: c.get("source_tier") for c in chunks}
    dense = BgeM3(chunks)
    lists = {}
    for q in questions:
        key, tr = (q["qid"], q["lang"]), trans[(q["qid"], q["lang"])]
        orig = [c for c, _ in dense.search(q["text"], k=50, allowed=allowed[key])]
        tran = [c for c, _ in dense.search(tr, k=50, allowed=allowed[key])]
        lists[key] = {"bge_m3": orig, "bge_m3 + translation": tran,
                      "bge_m3 multi-query (RRF)": [c for c, _ in rrf([orig, tran])]}
    dense.unload()
    rr = Reranker(dense, chunks)   # dense is not searched again: candidates are passed in below
    for q in questions:
        key = (q["qid"], q["lang"])
        top = lists[key]["bge_m3"][:DEPTH]
        union = list(dict.fromkeys(top + lists[key]["bge_m3 + translation"][:DEPTH]))
        for name, cands, query in (("rerank (v0.1 best)", top, q["text"]),
                                   ("rerank, union candidates", union, q["text"]),
                                   ("rerank by translation", top, trans[key]),
                                   ("rerank by translation, union", union, trans[key])):
            s = rr.scores(query, [rr.text[c] for c in cands])
            lists[key][name] = [c for c, _ in sorted(zip(cands, s.tolist()), key=lambda x: -x[1])]
        lists[key]["rerank by translation + tier cap"] = tier_cap(lists[key]["rerank by translation"],
                                                                 lambda c: tier[c] == "regulation")

    names = list(next(iter(lists.values())))
    hit = {n: {k: {key: E.is_hit(lists[key][n][:k], q["gold_chunk_ids"], q["gold_match"])
                   for q in questions for key in [(q["qid"], q["lang"])]} for k in KS} for n in names}

    def r(rows: list[bool]) -> str:
        return f"{sum(rows) / len(rows):.3f}" if rows else "–"

    out = [f"# Retrieval checks ({args.split} split, program filter `{args.program}`)", "",
           f"{len(questions)} question-language pairs (refusals excluded). Exploratory: added after the "
           "test results were known.", "", "## Recall@k", "",
           "| config | " + " | ".join(f"@{k}" for k in KS) + " |", "|---" * (len(KS) + 1) + "|"]
    for n in names:
        out.append(f"| {n} | " + " | ".join(r(list(hit[n][k].values())) for k in KS) + " |")

    by = defaultdict(list)
    for q in questions:
        by[("type", q["type"])].append((q["qid"], q["lang"]))
        by[("lang", q["lang"])].append((q["qid"], q["lang"]))
        by[("source", q["source"])].append((q["qid"], q["lang"]))
    out += ["", "## By group (Recall@5 / @10)", "",
            "| group | n | " + " | ".join(names) + " |", "|---|---" + "|---" * len(names) + "|"]
    for g, keys in sorted(by.items()):
        cells = [f"{r([hit[n][5][k] for k in keys])} / {r([hit[n][10][k] for k in keys])}" for n in names]
        out.append(f"| {g[1]} | {len(keys)} | " + " | ".join(cells) + " |")

    out += ["", "## Share of the top 5 that is not binding regulation (exam-office page, student guide)", "",
            "| config | lower-tier share of top-5 slots | ranked first |", "|---|---|---|"]
    for n in names:
        slots = [tier[c] != "regulation" for key in lists for c in lists[key][n][:5]]
        first = [tier[lists[key][n][0]] != "regulation" for key in lists if lists[key][n]]
        out.append(f"| {n} | {r(slots)} | {r(first)} |")

    base = hit["rerank (v0.1 best)"][5]
    out += ["", "## Exact McNemar at k = 5 against the v0.1 best (per language)", "",
            "| config | lang | v0.1 | config | v0.1-only | config-only | p |", "|---|---|---|---|---|---|---|"]
    for n in names:
        if n == "rerank (v0.1 best)":
            continue
        for lang in ("zh", "en", "de"):
            keys = [k for k in base if k[1] == lang]
            a = sum(base[k] and not hit[n][5][k] for k in keys)
            b = sum(hit[n][5][k] and not base[k] for k in keys)
            out.append(f"| {n} | {lang} | {r([base[k] for k in keys])} | {r([hit[n][5][k] for k in keys])} | "
                       f"{a} | {b} | {E.mcnemar_exact(a, b):.3f} |")
    text = "\n".join(out) + "\n"
    path = E.RESULTS / f"retrieval_checks_{args.split}.md"
    path.write_text(text, encoding="utf-8")
    print(text)
    print(f"-> {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
