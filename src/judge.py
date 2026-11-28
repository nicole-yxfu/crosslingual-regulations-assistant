"""LLM judge for answers, validated against human labels (W4).

    python src/judge.py sheet --split test            # 20 Chinese answers to label by hand (blind)
    python src/judge.py import                         # sheet -> labels file(s)
    python src/judge.py run --split test --judge gpt-5.4
    python src/judge.py agree --judge gpt-5.4          # judge vs human labels: accuracy, Cohen's kappa

Two verdicts per answered question (refusals are scored automatically, not here):

  faithful   yes      every statement in the answer is supported by the passages it cites
             partial  some statement is not supported
             no       the main statement is not supported, or contradicted
  correct    yes      agrees with the reviewed reference answer on its key points
             partial  a key point is missing or wrong, the main point is right
             no       the main point is wrong

The judge is used for the remaining answers only if it agrees with the human
labels well enough; the agreement is reported either way. Human labels come
first and are blind: the sheet contains no judge output, and the sample is drawn
with a fixed seed before the judge runs.

Scope of the human check (author's decision, 2026-11-25): 20 answers to Chinese
questions, `correct` only, compared with the reviewed reference answer (which is
in Chinese for synthetic questions). `faithful` is not labelled by hand: whether
answers stay with their sources is measured automatically (gold cited, verbatim
quotes, see src/eval_answer.py), and the author reads German at B1. So the
judge's `correct` is validated on Chinese answers only; `faithful` is reported
as an unvalidated judge verdict.

Labels for public questions go to data/eval/judge_labels.jsonl (committed);
labels for WhatsApp questions to data/local/eval/judge_labels.jsonl.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from collections import Counter
from pathlib import Path

from answer import (
    ANSWERS,
    DEFAULT_RETRIEVAL,
    LOCAL_ANSWERS,
    build_prompt,
    load_answers,
    load_split,
    prompt_hash,
    retrieve,
)
from eval_questions import is_private
from llm import DEFAULT_DEPLOYMENT, load_env

ROOT = Path(__file__).resolve().parent.parent
SHEET = ROOT / "data" / "local" / "review" / "judge_labels_sheet.csv"
LABELS = ROOT / "data" / "eval" / "judge_labels.jsonl"
LOCAL_LABELS = ROOT / "data" / "local" / "eval" / "judge_labels.jsonl"
VERDICTS = ("yes", "partial", "no")
SAMPLE_SEED, SAMPLE_PER_LANG, SAMPLE_LANGS = 20261126, 20, ("zh",)

JUDGE_V1 = """You check answers of a study-regulations assistant for students of the M.Sc. Computational Linguistics (University of Stuttgart).

You get the student's question, a reference answer written and reviewed by a person (it may be in another language than the answer), the assistant's answer, and the full German text of every passage the answer cites.

Give two independent verdicts:
- faithful: is every statement in the answer supported by the cited passages? yes = all supported; partial = at least one statement is not supported; no = the main statement is not supported or is contradicted. Judge only against the cited passages, not against your own knowledge.
- correct: does the answer agree with the reference answer on its key points? yes = all key points; partial = the main point is right but a key point is missing or wrong; no = the main point is wrong. Extra correct detail is fine.

Write the reasons first, one or two sentences each, then the verdicts."""

JUDGE_V2 = """You check answers of a study-regulations assistant for students of the M.Sc. Computational Linguistics (University of Stuttgart).

You get the student's question, a reference answer written and reviewed by a person (it may be in another language than the answer), the assistant's answer, and the full German text of every passage the answer cites.

Give two independent verdicts:
- faithful: is every statement in the answer supported by the cited passages? yes = all supported; partial = at least one statement is not supported; no = the main statement is not supported or is contradicted. Judge only against the cited passages, not against your own knowledge.
- correct: does the answer get the key points right? Key points are what this student needs for the question as asked: the main conclusion, and any condition, deadline or number that changes what the student must do. Not key points: background the reference adds, rules for other groups of students (for example students under another PO version) unless the question asks about them, and which § / Abs. number is cited. yes = all key points right; partial = the main conclusion is right but a key point is missing or wrong; no = the main conclusion is wrong or missing, including when the answer says the regulations do not cover something the reference answers.

Write the reasons first, one or two sentences each, then the verdicts."""

# v1: first version; v2 (2026-11-26) defines "key points" after v1 disagreed with the
# 20 human labels (agreement 0.40). v2 is calibrated on those same 20 labels: in-sample.
JUDGE_PROMPTS = {"v1": JUDGE_V1, "v2": JUDGE_V2}
JUDGE_VERSION = "v2"

JUDGE_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["faithful_reason", "faithful", "correct_reason", "correct"],
    "properties": {"faithful_reason": {"type": "string"}, "faithful": {"type": "string", "enum": list(VERDICTS)},
                   "correct_reason": {"type": "string"}, "correct": {"type": "string", "enum": list(VERDICTS)}},
}


def current_answers(split: str, retrieval: str = DEFAULT_RETRIEVAL, model: str | None = None,
                    files: list[Path] | None = None, agent: bool = False,
                    qtype: str | None = None) -> list[tuple[dict, dict]]:
    """(question, answer row) for the answers made with the current prompt (or the agent's)."""
    from retrieval import load_chunks

    chunks = {c["chunk_id"]: c for c in load_chunks()}
    questions = [q for q in load_split(split, files=files) if qtype is None or q["type"] == qtype]
    if agent:
        from agent import agent_hash, load_traces
        traces = load_traces(model or load_env().get("AZURE_OPENAI_DEPLOYMENT", DEFAULT_DEPLOYMENT))
        pairs = [(q, traces.get((q["qid"], q["lang"], agent_hash(q)))) for q in questions]
        missing = [f"{q['qid']}/{q['lang']}" for q, r in pairs if r is None]
        if missing:
            raise SystemExit(f"no agent trace for {missing[:3]}…: run src/agent.py run")
        return pairs
    retrieved = retrieve(questions, list(chunks.values()), retrieval)
    deployment = model or load_env().get("AZURE_OPENAI_DEPLOYMENT", DEFAULT_DEPLOYMENT)
    cache = load_answers(deployment, "open")
    out = []
    for q in questions:
        ids = retrieved[(q["qid"], q["lang"])]
        row = cache.get((q["qid"], q["lang"], prompt_hash(*build_prompt(q, [chunks[c] for c in ids]))))
        if row is None:
            raise SystemExit(f"no answer for {q['qid']}/{q['lang']}: run src/answer.py run --split {split}")
        out.append((q, row))
    return out


def cited_text(row: dict, chunks: dict[str, dict]) -> list[tuple[str, str]]:
    seen, out = set(), []
    for c in row["output"]["citations"]:
        cid = c["chunk_id"] if "chunk_id" in c else row["retrieved"][c["passage"] - 1]
        if cid in chunks and cid not in seen:
            seen.add(cid)
            out.append((chunks[cid]["citation"], " ".join(chunks[cid]["text"].split())))
    return out


def judge_user(q: dict, row: dict, chunks: dict[str, dict]) -> str:
    passages = "\n\n".join(f"[{cit}]\n{text}" for cit, text in cited_text(row, chunks)) or "(none)"
    return (f"Question ({q['lang']}): {q['text']}\n\nReference answer: {q.get('expected_answer', '')}\n\n"
            f"Assistant's answer: {row['output']['answer']}\n\nCited passages:\n\n{passages}")


def sample(pairs: list[tuple[dict, dict]]) -> list[tuple[dict, dict]]:
    """SAMPLE_PER_LANG answered, answerable questions per language, fixed seed, spread over types."""
    rng = random.Random(SAMPLE_SEED)
    picked = []
    for lang in SAMPLE_LANGS:
        pool = [(q, r) for q, r in pairs if q["lang"] == lang and q["type"] != "refusal" and r["output"]["answerable"]]
        pool.sort(key=lambda p: p[0]["qid"])
        rng.shuffle(pool)
        by_type: dict[str, list] = {}
        for p in pool:
            by_type.setdefault(p[0]["type"], []).append(p)
        while len([p for p in picked if p[0]["lang"] == lang]) < SAMPLE_PER_LANG and any(by_type.values()):
            for t in sorted(by_type):                      # round robin over types
                if by_type[t] and len([p for p in picked if p[0]["lang"] == lang]) < SAMPLE_PER_LANG:
                    picked.append(by_type[t].pop())
    return picked


def kappa(a: list[str], b: list[str]) -> float:
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(a) | set(b)) / (n * n)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def load_labels() -> dict[tuple[str, str], dict]:
    out = {}
    for path in (LABELS, LOCAL_LABELS):
        if path.exists():
            with path.open(encoding="utf-8") as f:
                for r in map(json.loads, f):
                    out[(r["qid"], r["lang"])] = r
    return out


def judgements_path(judge: str, private: bool, version: str = JUDGE_VERSION) -> Path:
    return (LOCAL_ANSWERS if private else ANSWERS) / f"judge_{judge}_{version}.jsonl"


def load_judgements(judge: str, version: str = JUDGE_VERSION) -> dict[tuple[str, str, str], dict]:
    out = {}
    for private in (False, True):
        path = judgements_path(judge, private, version)
        if path.exists():
            with path.open(encoding="utf-8") as f:
                for r in map(json.loads, f):
                    out[(r["qid"], r["lang"], r["answer_hash"])] = r
    return out


def answer_hash(row: dict) -> str:
    return prompt_hash(row["prompt_hash"], json.dumps(row["output"], ensure_ascii=False, sort_keys=True))


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sheet")
    s.add_argument("--split", default="test")
    s.add_argument("--retrieval", default="r1", help="the human labels were made on r1 answers")
    i = sub.add_parser("import")
    i.add_argument("--split", default="test", help="the split the sheet was drawn from")
    i.add_argument("--retrieval", default="r1")
    r = sub.add_parser("run")
    r.add_argument("--split", default="test")
    r.add_argument("--retrieval", default=DEFAULT_RETRIEVAL)
    r.add_argument("--answers-model", default=None, help="deployment whose answers are judged (default: .env)")
    r.add_argument("--questions", type=Path, nargs="*", default=None, help="question files instead of the eval set")
    r.add_argument("--agent", action="store_true", help="judge the agent's answers (src/agent.py traces)")
    r.add_argument("--type", default=None)
    r.add_argument("--judge", required=True, help="Azure deployment name of the judge model")
    r.add_argument("--version", default=JUDGE_VERSION, choices=sorted(JUDGE_PROMPTS))
    a = sub.add_parser("agree")
    a.add_argument("--judge", required=True)
    a.add_argument("--version", default=JUDGE_VERSION, choices=sorted(JUDGE_PROMPTS))
    args = p.parse_args(argv)

    from retrieval import load_chunks
    chunks = {c["chunk_id"]: c for c in load_chunks()}

    if args.cmd == "sheet":
        if SHEET.exists():
            raise SystemExit(f"{SHEET} exists: import it or move it first")
        picked = sample(current_answers(args.split, args.retrieval))
        SHEET.parent.mkdir(parents=True, exist_ok=True)
        cols = ["qid", "lang", "type", "question", "answer", "reference_answer", "correct", "comment", "citations"]
        with SHEET.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols, quoting=csv.QUOTE_ALL)
            w.writeheader()
            for q, row in picked:
                cites = "\n".join(f"[{c['passage']}] {chunks[row['retrieved'][c['passage'] - 1]]['citation']}: "
                                  f"{c['quote']}" for c in row["output"]["citations"])
                w.writerow({"qid": q["qid"], "lang": q["lang"], "type": q["type"], "question": q["text"],
                            "answer": row["output"]["answer"], "reference_answer": q.get("expected_answer", ""),
                            "correct": "", "comment": "", "citations": cites})
        print(f"{len(picked)} answers -> {SHEET}\nfill `correct` with yes / partial / no")
        return 0

    if args.cmd == "import":
        with SHEET.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        bad = [f"{r['qid']}/{r['lang']}" for r in rows if r["correct"].strip().lower() not in VERDICTS]
        if bad:
            raise SystemExit(f"fill `correct` (yes / partial / no) for: {bad}")
        questions = {(q["qid"], q["lang"]): q for q in load_split(args.split)}
        pairs = dict(((q["qid"], q["lang"]), row) for q, row in current_answers(args.split, args.retrieval))
        out = {False: [], True: []}
        for r in rows:
            key = (r["qid"], r["lang"])
            out[is_private(questions[key])].append({
                "qid": r["qid"], "lang": r["lang"], "answer_hash": answer_hash(pairs[key]),
                "correct": r["correct"].strip().lower(),
                "comment": r["comment"].strip()})
        for private, labels in out.items():
            if labels:
                path = LOCAL_LABELS if private else LABELS
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("w", encoding="utf-8") as f:
                    for lab in labels:
                        f.write(json.dumps(lab, ensure_ascii=False) + "\n")
                print(f"{len(labels)} labels -> {path.relative_to(ROOT)}")
        return 0

    if args.cmd == "run":
        from llm import LLM, chat_json
        llm = LLM.from_env(args.judge)
        done = load_judgements(args.judge, args.version)
        new = 0
        for q, row in current_answers(args.split, args.retrieval, args.answers_model, args.questions,
                                      args.agent, args.type):
            if q["type"] == "refusal" or not row["output"]["answerable"]:
                continue
            h = answer_hash(row)
            if (q["qid"], q["lang"], h) in done:
                continue
            verdict = chat_json(llm, JUDGE_PROMPTS[args.version], judge_user(q, row, chunks), JUDGE_SCHEMA)
            rec = {"qid": q["qid"], "lang": q["lang"], "answer_hash": h, "judge": args.judge,
                   "judge_version": args.version, **verdict}
            path = judgements_path(args.judge, is_private(q), args.version)
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            new += 1
        print(f"{new} new judgements | {llm.usage}")
        return 0

    # agree
    labels = load_labels()
    judged = load_judgements(args.judge, args.version)
    pairs = [(lab, judged.get((k[0], k[1], lab["answer_hash"]))) for k, lab in labels.items()]
    pairs = [(lab, j) for lab, j in pairs if j]
    if not pairs:
        raise SystemExit("no labelled answer has a judgement yet: run `judge.py run` first")
    for field in ("correct",):
        h, m = [lab[field] for lab, _ in pairs], [j[field] for _, j in pairs]
        hb, mb = [str(x == "yes") for x in h], [str(x == "yes") for x in m]
        agree3 = sum(a == b for a, b in zip(h, m)) / len(h)
        agree2 = sum(a == b for a, b in zip(hb, mb)) / len(h)
        print(f"{field}: n={len(pairs)} | 3 classes: agreement {agree3:.2f}, kappa {kappa(h, m):.2f} "
              f"| yes vs not: agreement {agree2:.2f}, kappa {kappa(hb, mb):.2f}")
        print("   human:", dict(Counter(h)), " judge:", dict(Counter(m)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
