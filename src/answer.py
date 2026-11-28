"""Cited answers with refusal (W4).

    python src/answer.py run --split dev                  # retrieve, then answer (Azure), cached
    python src/answer.py run --split test
    python src/answer.py run --split test --closed-book   # control: no passages, citations from memory
    python src/answer.py show q001 zh --split dev         # print one answer

Pipeline per question:

1. Which PO applies: rule-based (src/versions.py, § 30), never the LLM. The
   result is given to the model as a fact ("PO 2017 applies because ...").
2. Retrieval: the best v0.1 setting. Version + program filter, BGE-M3 top 20,
   reranked by bge-reranker-v2-m3, top 5 passages. Cached per question.
3. Answer: gpt-5.4-mini with structured output (strict JSON schema):
       answerable   false = refusal (the passages do not answer the question)
       answer       in the language of the question, without German quotes
       citations    [{passage: 1-5, quote: verbatim German text from it}]
       missing      for a refusal: what the passages lack
   Keeping quotes out of `answer` lets the language of the answer be checked on
   the answer text alone, and every quote be checked against its passage.

Closed-book control (--closed-book): same question and student facts, no
passages; citations are free text ("§ 19 Abs. 2 PO M.Sc. CL 2024") and are
checked against the corpus afterwards (src/eval_answer.py): how often does the
model cite a § that does not exist, or the wrong one?

Answers are cached by (qid, lang, deployment, mode, prompt hash): re-running
costs nothing, and changing the prompt re-asks only what changed. Public answers
go to results/answers/, answers to the private WhatsApp questions to
data/local/answers/ (they would reveal the question).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

from eval_questions import default_question_files, is_private
from evaluate import DEV_SPLIT, DRAFT_MARK, EVAL_AS_OF, allowed_ids, load_questions, select_split
from versions import PO_2017, get_applicable_po

ROOT = Path(__file__).resolve().parent.parent
ANSWERS = ROOT / "results" / "answers"
LOCAL_ANSWERS = ROOT / "data" / "local" / "answers"
RETRIEVAL_CACHE = ROOT / "data" / "processed" / "cache" / "answer_retrieval.json"
PROGRAM = "msc_cl"
# r1: the v0.1 best setting (BGE-M3 top 20 -> reranker scored with the question as asked, 5 passages).
# r2 (2026-11-26): the reranker scores with the German glossary translation of the question
#     (monolingual pairs; Recall@5 0.717 -> 0.789 on test, exploratory, dev unchanged) and
#     the answer model gets 10 passages (Recall@10 0.865). Fixed values, nothing tuned.
RETRIEVAL_CONFIGS = {"r1": {"k": 5, "score_with": "question"}, "r2": {"k": 10, "score_with": "translation"}}
DEFAULT_RETRIEVAL = "r2"
K = RETRIEVAL_CONFIGS["r1"]["k"]
LANG_NAMES = {"zh": "Chinese", "en": "English", "de": "German"}
TIER_LABELS = {
    "regulation": "binding regulation",
    "procedure": "official exam-office page, not legally binding",
    "guide": "unofficial student guide from 2020, may be outdated",
}

SYSTEM_OPEN = """You answer questions from students of the M.Sc. Computational Linguistics at the University of Stuttgart about their examination regulations.

Rules:
1. Use only the numbered passages. Do not use outside knowledge.
2. Write `answer` in {language}, short and direct, for a student. Name the § and Abs. you rely on. Do not put German quotations into `answer`.
3. Support every statement with a citation: the passage number and a quote copied character for character from that passage: one continuous excerpt of one or two sentences, German as in the passage, with no omissions and no "...". Quote only the passage text, never its header line.
4. If the passages answer part of the question, answer that part (answerable true) and say in `answer` which part they do not cover.
5. If the passages do not contain what is asked (the rule, number, deadline or condition), set answerable to false, leave citations empty, say briefly in `answer` (in {language}) that the regulations provided do not cover it, and state in `missing` what is missing. Saying that the passages do not mention something is not an answer: it is answerable false. Do not guess, and do not answer from a regulation of another study program.
6. Sources have ranks: binding regulation > exam-office page > student guide. If a lower source contradicts a regulation, follow the regulation and point out the contradiction.
7. Apply only the regulation version stated under "Student".
`missing` is an empty string when answerable is true."""

SYSTEM_CLOSED = """You answer questions from students of the M.Sc. Computational Linguistics at the University of Stuttgart about their examination regulations (Prüfungsordnung, PO M.Sc. CL 2024 or 2017). No documents are provided: answer from what you know.

Rules:
1. Write `answer` in {language}, short and direct, for a student. Do not put German quotations into `answer`.
2. For every statement give a citation: the provision as "§ <n> Abs. <m> PO M.Sc. CL <year>" and, if you know it, the German wording.
3. If you do not know the answer, set answerable to false, leave citations empty, and state in `missing` what you would need.
4. Apply only the regulation version stated under "Student".
`missing` is an empty string when answerable is true."""


def schema(closed_book: bool, n_passages: int) -> dict:
    if closed_book:
        cite = {"type": "object", "additionalProperties": False, "required": ["citation", "quote"],
                "properties": {"citation": {"type": "string"}, "quote": {"type": "string"}}}
    else:
        cite = {"type": "object", "additionalProperties": False, "required": ["passage", "quote"],
                "properties": {"passage": {"type": "integer", "enum": list(range(1, n_passages + 1))},
                               "quote": {"type": "string"}}}
    return {"type": "object", "additionalProperties": False,
            "required": ["answerable", "answer", "citations", "missing"],
            "properties": {"answerable": {"type": "boolean"}, "answer": {"type": "string"},
                           "citations": {"type": "array", "items": cite},
                           "missing": {"type": "string"}}}


def student_facts(q: dict, cite: bool = True) -> str:
    """The applicable PO, decided by the rules. `cite` adds the § 30 provision behind
    the decision; the closed-book control leaves it out, because the first closed-book
    run copied that one § ("§ 30 Abs. 1") into 37 of its 43 citations."""
    a = get_applicable_po(q["enrollment_date"], q["switched_to_new_po"], as_of=EVAL_AS_OF)
    version = "PO M.Sc. CL 2017" if a.doc_id == PO_2017 else "PO M.Sc. CL 2024"
    if q["enrollment_date"] is None:
        who = "No enrollment date given."
    else:
        switched = {True: "switched to PO 2024", False: "did not switch", None: "did not switch"}
        who = f"Enrolled {q['enrollment_date']}, {switched[q['switched_to_new_po']]}."
    basis = f" ({a.citation})" if cite else ""
    return f"Student: M.Sc. Computational Linguistics. {who} Applicable regulation: {version}{basis}."


def passages_block(chunks: list[dict]) -> str:
    parts = []
    for i, c in enumerate(chunks, 1):
        label = TIER_LABELS.get(c.get("source_tier"), c.get("source_tier", ""))
        title = f" {c['paragraph_title']}" if c.get("paragraph_title") else ""
        text = " ".join(c["text"].split())
        parts.append(f"[{i}] {c['citation']}{title} ({label})\n{text}")
    return "\n\n".join(parts)


def build_prompt(q: dict, chunks: list[dict] | None) -> tuple[str, str]:
    language = LANG_NAMES[q["lang"]]
    if chunks is None:
        return SYSTEM_CLOSED.format(language=language), f"{student_facts(q, cite=False)}\n\nQuestion: {q['text']}"
    return (SYSTEM_OPEN.format(language=language),
            f"{student_facts(q)}\n\nPassages:\n\n{passages_block(chunks)}\n\nQuestion: {q['text']}")


def prompt_hash(system: str, user: str) -> str:
    return hashlib.sha256(f"{system}\n\x00\n{user}".encode()).hexdigest()[:12]


# ---------------------------------------------------------------- retrieval

def retrieval_key(q: dict, config: str = "r1") -> str:
    base = [q["qid"], q["lang"], q["text"], q["enrollment_date"], q["switched_to_new_po"], PROGRAM]
    if config == "r1":   # unchanged signature, so the r1 cache stays valid
        sig = base + [K, "bge-m3+bge-reranker-v2-m3@20", EVAL_AS_OF.isoformat()]
    else:
        sig = base + [config, RETRIEVAL_CONFIGS[config], "bge-m3+bge-reranker-v2-m3@20", EVAL_AS_OF.isoformat()]
    return hashlib.sha256(json.dumps(sig, ensure_ascii=False).encode()).hexdigest()[:16]


def retrieve(questions: list[dict], chunks: list[dict], config: str = DEFAULT_RETRIEVAL) -> dict[tuple[str, str], list[str]]:
    """Top-k chunk ids per question for a retrieval config (r1 / r2). Cached on disk (no question text in it)."""
    cfg = RETRIEVAL_CONFIGS[config]
    cache = json.loads(RETRIEVAL_CACHE.read_text(encoding="utf-8")) if RETRIEVAL_CACHE.exists() else {}
    todo = [q for q in questions if retrieval_key(q, config) not in cache]
    if todo:
        from retrieval import BgeM3, Reranker

        score_query = {(q["qid"], q["lang"]): q["text"] for q in todo}
        if cfg["score_with"] == "translation":
            from llm import DEFAULT_DEPLOYMENT
            from translate import load_translations
            score_query = load_translations(DEFAULT_DEPLOYMENT, "glossary", todo)   # German stays as asked
        dense = BgeM3(chunks)
        allowed = {retrieval_key(q, config): allowed_ids(q, chunks, EVAL_AS_OF, True, PROGRAM) for q in todo}
        for q in todo:                       # encode every query first, then free BGE-M3 (8 GB machine)
            dense.encode_query(q["text"])
        dense.unload()
        rerank = Reranker(dense, chunks)
        for n, q in enumerate(todo, 1):
            key = retrieval_key(q, config)
            top = rerank.search(q["text"], k=cfg["k"], allowed=allowed[key],
                                score_query=score_query[(q["qid"], q["lang"])])
            cache[key] = [cid for cid, _ in top]
            if n % 50 == 0:
                print(f"  retrieved {n}/{len(todo)}", flush=True)
        RETRIEVAL_CACHE.parent.mkdir(parents=True, exist_ok=True)
        RETRIEVAL_CACHE.write_text(json.dumps(cache), encoding="utf-8")
    return {(q["qid"], q["lang"]): cache[retrieval_key(q, config)] for q in questions}


# ---------------------------------------------------------------- answers

def answers_path(deployment: str, mode: str, private: bool) -> Path:
    return (LOCAL_ANSWERS if private else ANSWERS) / f"{deployment}_{mode}.jsonl"


def load_answers(deployment: str, mode: str) -> dict[tuple[str, str, str], dict]:
    out = {}
    for private in (False, True):
        path = answers_path(deployment, mode, private)
        if path.exists():
            with path.open(encoding="utf-8") as f:
                for row in map(json.loads, f):
                    out[(row["qid"], row["lang"], row["prompt_hash"])] = row   # later lines win
    return out


def answer_all(questions: list[dict], chunks_by_id: dict[str, dict], retrieved: dict | None,
               llm, closed_book: bool) -> tuple[list[dict], int]:
    from llm import chat_json

    mode = "closed" if closed_book else "open"
    cache = load_answers(llm.deployment, mode)
    rows, new = [], 0
    for n, q in enumerate(questions, 1):
        ids = None if closed_book else retrieved[(q["qid"], q["lang"])]
        system, user = build_prompt(q, None if closed_book else [chunks_by_id[c] for c in ids])
        h = prompt_hash(system, user)
        row = cache.get((q["qid"], q["lang"], h))
        if row is None:
            before = (llm.usage.prompt_tokens, llm.usage.completion_tokens)
            t0 = time.time()
            from llm import ContentFiltered
            try:
                out, filtered = chat_json(llm, system, user, schema(closed_book, len(ids or []))), False
            except ContentFiltered:   # counted as not answered; reported separately
                out = {"answerable": False, "answer": "", "citations": [],
                       "missing": "blocked by the Azure content filter"}
                filtered = True
            row = {"qid": q["qid"], "lang": q["lang"], "source": q["source"], "type": q["type"],
                   "deployment": llm.deployment, "mode": mode, "prompt_hash": h, "retrieved": ids, "output": out,
                   "content_filtered": filtered,
                   "prompt_tokens": llm.usage.prompt_tokens - before[0],
                   "completion_tokens": llm.usage.completion_tokens - before[1],
                   "latency_s": round(time.time() - t0, 2)}
            path = answers_path(llm.deployment, mode, is_private(q))
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            new += 1
            if new % 25 == 0:
                print(f"  answered {n}/{len(questions)} ({new} new) | {llm.usage}", flush=True)
        rows.append(row)
    return rows, new


def load_split(split: str, allow_drafts: bool = False, files: list[Path] | None = None) -> list[dict]:
    """files: other question files (e.g. the WhatsApp holdout); they have no dev split."""
    questions = [q for p in (files or default_question_files()) for q in load_questions(p)]
    drafts = sorted({q["qid"] for q in questions if DRAFT_MARK in (q.get("notes") or "")})
    if drafts and not allow_drafts:
        raise SystemExit(f"unreviewed draft questions {drafts}: review them first")
    if files:
        return questions
    dev = set(json.loads(DEV_SPLIT.read_text(encoding="utf-8"))["dev"])
    return select_split(questions, split, dev)


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--split", choices=["dev", "test", "all"], default="dev")
    r.add_argument("--closed-book", action="store_true")
    r.add_argument("--limit", type=int, default=None, help="first N questions only (smoke test)")
    r.add_argument("--allow-drafts", action="store_true", help="pipeline check before the review is done")
    r.add_argument("--retrieval", choices=sorted(RETRIEVAL_CONFIGS), default=DEFAULT_RETRIEVAL)
    r.add_argument("--model", default=None, help="Azure deployment that answers (default: AZURE_OPENAI_DEPLOYMENT)")
    r.add_argument("--questions", type=Path, nargs="*", default=None, help="question files instead of the eval set")
    s = sub.add_parser("show")
    s.add_argument("qid")
    s.add_argument("lang")
    s.add_argument("--closed-book", action="store_true")
    s.add_argument("--deployment", default=None)
    args = p.parse_args(argv)

    from retrieval import load_chunks

    chunks = load_chunks()
    chunks_by_id = {c["chunk_id"]: c for c in chunks}

    if args.cmd == "show":
        from llm import DEFAULT_DEPLOYMENT, load_env
        dep = args.deployment or load_env().get("AZURE_OPENAI_DEPLOYMENT", DEFAULT_DEPLOYMENT)
        rows = [r for r in load_answers(dep, "closed" if args.closed_book else "open").values()
                if r["qid"] == args.qid and r["lang"] == args.lang]
        if not rows:
            raise SystemExit("no cached answer")
        row = rows[-1]
        print(json.dumps(row["output"], ensure_ascii=False, indent=2))
        for i, cid in enumerate(row["retrieved"] or [], 1):
            print(f"[{i}] {chunks_by_id[cid]['citation'] if cid in chunks_by_id else cid}")
        return 0

    from llm import LLM

    questions = load_split(args.split, args.allow_drafts, args.questions)[: args.limit]
    llm = LLM.from_env(args.model)
    retrieved = None if args.closed_book else retrieve(questions, chunks, args.retrieval)
    rows, new = answer_all(questions, chunks_by_id, retrieved, llm, args.closed_book)
    refused = sum(not r["output"]["answerable"] for r in rows)
    print(f"{len(rows)} answers ({new} new, {refused} refusals) | {llm.usage}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
