"""One command for the W2/W3 retrieval comparison.

    python scripts/run_baselines.py                      # frozen set, test split (default)
    python scripts/run_baselines.py --translate          # first translate what is not cached (Azure, ~$0.3)
    python scripts/run_baselines.py data/eval/examples.jsonl   # pipeline check
    python scripts/run_baselines.py --program msc_cl     # with the program filter (distractor POs removed)

Runs seven configurations on the same questions, loading each model once:

    bm25    + original question   (the floor: no translation)
    bm25    + plain translation
    bm25    + glossary translation
    bge_m3  + original question   (multilingual dense)
    rrf     + plain translation   (BM25 on the translation, BGE-M3 on the original)
    rrf     + glossary translation
    rerank  + original question   (bge-reranker-v2-m3 over BGE-M3's top 20; added in W3)

and writes results/<name>_<config>.jsonl per configuration plus
results/<name>_summary.md: Recall@k by question language and source, and exact
McNemar tests for the comparisons fixed below (chosen before any result was
seen, so they are not picked after the fact).

With --program the files are named <name>_<program>_… and the summary adds,
per configuration, open corpus vs program filter (McNemar per language). That
comparison was added after the first test run (distractor POs filled 42 % of
BGE-M3's top 5), so it is reported as such, not as a pre-registered test.

Same guards as src/evaluate.py: refuses unreviewed drafts, and on the frozen
set reports the test split only (data/eval/dev_split.json is left out).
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
from eval_questions import default_question_files, is_private  # noqa: E402
from llm import DEFAULT_DEPLOYMENT, load_env  # noqa: E402
from retrieval import BM25, BgeM3, Reranker, load_chunks  # noqa: E402
from translate import load_translations  # noqa: E402

CONFIGS = [("bm25", "original"), ("bm25", "plain"), ("bm25", "glossary"),
           ("bge_m3", "original"), ("rrf", "plain"), ("rrf", "glossary"), ("rerank", "original")]
# (A, B, question it answers) — fixed in advance
COMPARISONS = [
    (("bm25", "original"), ("bm25", "plain"), "does translating the question help BM25?"),
    (("bm25", "plain"), ("bm25", "glossary"), "does the glossary help the translation?"),
    (("bm25", "glossary"), ("bge_m3", "original"), "translate-then-BM25 vs multilingual dense"),
    (("bge_m3", "original"), ("rrf", "glossary"), "does fusion beat the best single retriever?"),
    # added after the first test run (2026-11-25), before any reranker result existed
    (("bge_m3", "original"), ("rerank", "original"), "does reranking BGE-M3's top 20 help?"),
]
LANG_ORDER = ["zh", "en", "de"]


def recall(rows: list[dict]) -> str:
    return f"{sum(r['hit'] for r in rows) / len(rows):.3f}" if rows else "–"


def gold_set_macro(rows: list[dict]) -> str:
    """Recall averaged over distinct gold sets, so frequent topics (withdrawal,
    electives) cannot dominate: questions with the same gold count once."""
    by_gold = defaultdict(list)
    for r in rows:
        by_gold[tuple(sorted(r["gold"]))].append(r["hit"])
    return f"{sum(sum(h) / len(h) for h in by_gold.values()) / len(by_gold):.3f}" if by_gold else "–"


def summary_table(results: dict, k: int) -> str:
    sources = sorted({r["source"] for rows in results.values() for r in rows})
    head = ["config", "all", "per gold set"] + LANG_ORDER + sources
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for (ret, query), rows in results.items():
        by = defaultdict(list)
        for r in rows:
            by[r["lang"]].append(r)
            by[r["source"]].append(r)
        cells = [f"{ret} + {query}", recall(rows), gold_set_macro(rows)] + [recall(by[c]) for c in LANG_ORDER + sources]
        lines.append("| " + " | ".join(cells) + " |")
    first = next(iter(results.values()))
    n_sets = len({tuple(sorted(r["gold"])) for r in first})
    return (f"Recall@{k}, n = {len(first)} question-language pairs (refusals excluded), "
            f"{n_sets} distinct gold sets\n\n" + "\n".join(lines))


def mcnemar_rows(ra: dict, rb: dict, label_a: str, label_b: str, question: str) -> list[str]:
    lines = []
    for lang in ["all"] + LANG_ORDER:
        keys = [k for k in ra if lang == "all" or k[1] == lang]
        if not keys:
            continue
        only_a = sum(ra[k] and not rb[k] for k in keys)
        only_b = sum(rb[k] and not ra[k] for k in keys)
        lines.append(f"| {label_a} | {label_b} | {question if lang == 'all' else ''} | {lang} | "
                     f"{sum(ra[k] for k in keys) / len(keys):.3f} | {sum(rb[k] for k in keys) / len(keys):.3f} | "
                     f"{only_a} | {only_b} | {E.mcnemar_exact(only_a, only_b):.4f} |")
    return lines


def filter_table(open_results: dict, filtered: dict) -> str | None:
    """Same configuration, open corpus (A) vs program filter (B).

    None when the open-corpus files cover other questions (e.g. the committed
    files include the private WhatsApp questions, a public clone does not):
    a paired test needs the same pairs on both sides.
    """
    for cfg in open_results:
        if {(r["qid"], r["lang"]) for r in open_results[cfg]} != {(r["qid"], r["lang"]) for r in filtered[cfg]}:
            return None
    lines = ["| A | B | question | lang | A | B | A-only | B-only | p |", "|" + "---|" * 9]
    for cfg in open_results:
        ra = {(r["qid"], r["lang"]): r["hit"] for r in open_results[cfg]}
        rb = {(r["qid"], r["lang"]): r["hit"] for r in filtered[cfg]}
        lines += mcnemar_rows(ra, rb, "+".join(cfg) + " open", "filtered", "")
    return "\n".join(lines)


def comparison_table(results: dict) -> str:
    lines = ["| A | B | question | lang | A | B | A-only | B-only | p |", "|" + "---|" * 9]
    for a, b, question in COMPARISONS:
        ra = {(r["qid"], r["lang"]): r["hit"] for r in results[a]}
        rb = {(r["qid"], r["lang"]): r["hit"] for r in results[b]}
        lines += mcnemar_rows(ra, rb, "+".join(a), "+".join(b), question)
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("questions", type=Path, nargs="*")
    p.add_argument("--k", type=int, default=5)
    p.add_argument("--split", choices=["test", "dev", "all"], default="test")
    p.add_argument("--translate", action="store_true", help="translate uncached questions first (calls Azure)")
    p.add_argument("--program", default=None, help="program filter, e.g. msc_cl (default: open corpus)")
    args = p.parse_args(argv)

    paths = args.questions or default_question_files()
    questions = [q for path in paths for q in E.load_questions(path)]
    drafts = sum(E.DRAFT_MARK in (q.get("notes") or "") for q in questions)
    if drafts:
        raise SystemExit(f"{drafts} unreviewed draft row(s): freeze the gold labels first")
    dev = set(json.loads(E.DEV_SPLIT.read_text(encoding="utf-8"))["dev"]) if E.DEV_SPLIT.exists() else set()
    is_examples = paths[0].name == "examples.jsonl"
    questions = questions if is_examples else E.select_split(questions, args.split, dev)
    open_name = paths[0].stem + ("" if is_examples else f"_{args.split}")
    name = open_name + (f"_{args.program}" if args.program else "")

    if args.translate:
        import translate
        for variant in ("plain", "glossary"):
            translate.main([str(path) for path in paths] + ["--variant", variant])
    deployment = load_env().get("AZURE_OPENAI_DEPLOYMENT", DEFAULT_DEPLOYMENT)
    queries = {v: load_translations(deployment, v, questions) for v in ("plain", "glossary")}
    queries["original"] = None

    chunks = load_chunks()
    bm25, dense = BM25(chunks), BgeM3(chunks)
    retrievers = {"bm25": bm25, "bge_m3": dense, "rrf": E.Fused(bm25, dense)}
    results = {}
    E.RESULTS.mkdir(parents=True, exist_ok=True)
    for ret, query in CONFIGS:   # rerank comes last: every query is encoded by then
        if ret == "rerank" and "rerank" not in retrievers:
            dense.unload()           # 8 GB machine: BGE-M3 + reranker together swap for hours
            retrievers["rerank"] = Reranker(dense, chunks)
        rows = E.run(questions, retrievers[ret], chunks, args.k, True, E.EVAL_AS_OF, queries[query], args.program)
        results[(ret, query)] = rows
        out = E.RESULTS / f"{name}_{ret}_{query}_k{args.k}.jsonl"
        with out.open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"{ret:>6} + {query:<8} Recall@{args.k} {recall(rows)}")

    private_note = ("\n\nThe whatsapp_group column is computed from questions that are kept out of this "
                    "repository (data/local/); only these aggregate numbers are published."
                    if any(is_private(q) for q in questions) else "")
    report = (f"# Retrieval comparison: {name}\n\n{summary_table(results, args.k)}{private_note}\n\n"
              f"## McNemar tests (exact, two-sided; comparisons fixed in advance)\n\n{comparison_table(results)}\n")
    if args.program:
        open_results = {}
        for ret, query in CONFIGS:
            f = E.RESULTS / f"{open_name}_{ret}_{query}_k{args.k}.jsonl"
            if f.exists():
                open_results[(ret, query)] = E.load_questions(f)
        table = filter_table(open_results, results) if open_results else None
        if table:
            report += (f"\n## Open corpus vs program filter `{args.program}` (added after the first test run)\n\n"
                       + table + "\n")
        elif open_results:
            print("open-corpus results cover other questions: run without --program first for the comparison")
    out = E.RESULTS / f"{name}_summary.md"
    out.write_text(report, encoding="utf-8")
    print(f"-> {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
