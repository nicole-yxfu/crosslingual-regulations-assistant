"""Evaluation question format, validator and gold-chunk lookup.

One JSONL line = one question in one language. The three language versions of a
question share the same `qid`.

    {"qid": "q001", "lang": "zh", "text": "挂科了能补考几次？",
     "type": "single", "enrollment_date": null, "switched_to_new_po": null,
     "gold_chunk_ids": ["po_msc_cl_2024:§19:Abs2", "po_msc_cl_2024:§19:Abs3"],
     "gold_match": "any", "source": "synthetic", "source_ref": "guide 1.3.4",
     "expected_answer": "一次；整个学业中第二次补考最多 3 次（§ 19 Abs. 2–3）", "notes": ""}

Rules (plan, "W1 开工前先定的三条规则"):
  * type: single | multi_step | refusal | version | source_conflict
  * gold_match: "any" = hit if any gold chunk is retrieved; "all" = every gold
    chunk must be retrieved. multi_step questions use "all" and need >= 2 gold.
  * refusal questions have no gold chunks (the corpus does not answer them).
  * enrollment_date: "YYYY-MM" or "YYYY-MM-DD" when the question depends on the
    student's start date, else null. Without it the current PO 2024 applies.
  * source: synthetic (drafted by Claude, reviewed by hand) | whatsapp_group (asked
    by students in the program's WhatsApp group, anonymised) — reported separately.
    source_ref says where a synthetic question came from (e.g. "guide 4.3").

Privacy: questions from the WhatsApp groups never go into the public repo. They
live in data/local/eval/questions_whatsapp_v1.jsonl (gitignored); only aggregate
numbers about them are published. A whatsapp_group question in a file outside
data/local/ is a validation error. qids are unique across both files.

Usage (no file = the public file plus the private one if it exists):
    python src/eval_questions.py validate
    python src/eval_questions.py validate data/eval/questions_v1.jsonl
    python src/eval_questions.py find Wiederholung zweite         # look up gold chunk ids
    python src/eval_questions.py overlap                           # question↔gold word overlap
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROCESSED = ROOT / "data" / "processed"
LOCAL = ROOT / "data" / "local"
PUBLIC_QUESTIONS = ROOT / "data" / "eval" / "questions_v1.jsonl"
# v1.1 addendum: 12 hard in-domain refusal questions, added before any answer was
# generated (the v1 refusals are all out-of-domain). Reported separately.
ADDENDUM_QUESTIONS = ROOT / "data" / "eval" / "questions_v1_1_refusal.jsonl"
PRIVATE_QUESTIONS = LOCAL / "eval" / "questions_whatsapp_v1.jsonl"
PRIVATE_SOURCES = {"whatsapp_group"}


def _local_only_docs() -> set[str]:
    """doc_ids marked local_only in data/sources.json (e.g. the student guide)."""
    path = ROOT / "data" / "sources.json"
    if not path.exists():
        return set()
    data = json.loads(path.read_text(encoding="utf-8"))
    docs = data["documents"] if isinstance(data, dict) else data
    return {d["doc_id"] for d in docs if d.get("local_only")}


LOCAL_ONLY_DOCS = _local_only_docs()
CORPUS_FILES = ("po_chunks.jsonl", "procedure_chunks.jsonl", "guide_chunks.jsonl")

LANGS = {"zh", "en", "de"}
TYPES = {"single", "multi_step", "refusal", "version", "source_conflict"}
SOURCES = {"synthetic", "whatsapp_group"}
REQUIRED = ("qid", "lang", "text", "type", "enrollment_date", "switched_to_new_po",
            "gold_chunk_ids", "gold_match", "source")
DATE_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])(-(0[1-9]|[12]\d|3[01]))?$")


def load_corpus(files=CORPUS_FILES) -> dict[str, dict]:
    chunks: dict[str, dict] = {}
    for name in files:
        path = PROCESSED / name
        if path.exists():
            with path.open(encoding="utf-8") as f:
                for line in f:
                    c = json.loads(line)
                    chunks[c["chunk_id"]] = c
    return chunks


def validate_question(q: dict, chunk_ids: set[str]) -> list[str]:
    """Return a list of problems with one question (empty = valid)."""
    errs = [f"missing field '{k}'" for k in REQUIRED if k not in q]
    if errs:
        return errs
    if q["lang"] not in LANGS:
        errs.append(f"lang must be one of {sorted(LANGS)}")
    if q["type"] not in TYPES:
        errs.append(f"type must be one of {sorted(TYPES)}")
    if q["source"] not in SOURCES:
        errs.append(f"source must be one of {sorted(SOURCES)}")
    if not str(q["text"]).strip():
        errs.append("empty text")
    if q["gold_match"] not in ("any", "all"):
        errs.append("gold_match must be 'any' or 'all'")
    if q["enrollment_date"] is not None and not DATE_RE.match(str(q["enrollment_date"])):
        errs.append("enrollment_date must be YYYY-MM, YYYY-MM-DD or null")
    if q["switched_to_new_po"] not in (True, False, None):
        errs.append("switched_to_new_po must be true, false or null")

    gold = q["gold_chunk_ids"]
    if not isinstance(gold, list):
        return errs + ["gold_chunk_ids must be a list"]
    # A local_only document (the guide) is absent on machines without the file,
    # e.g. in CI: its gold ids cannot be checked there, which is not an error.
    absent = {doc for doc in LOCAL_ONLY_DOCS if not any(c.startswith(doc + ":") for c in chunk_ids)}
    unknown = [g for g in gold if g not in chunk_ids and g.split(":", 1)[0] not in absent]
    if unknown:
        errs.append(f"unknown gold chunk ids: {unknown}")
    if q["type"] == "refusal" and gold:
        errs.append("refusal questions must have no gold chunks")
    if q["type"] != "refusal" and not gold:
        errs.append("non-refusal questions need at least one gold chunk")
    if q["type"] == "multi_step" and (q["gold_match"] != "all" or len(gold) < 2):
        errs.append("multi_step questions need gold_match 'all' and >= 2 gold chunks")

    # support_chunk_ids: further corpus text the expected_answer cites (e.g. § 30
    # for a version question, PO 2017 for a source conflict). Not scored for
    # retrieval; it makes every claim in the answer traceable.
    support = q.get("support_chunk_ids", [])
    if not isinstance(support, list):
        return errs + ["support_chunk_ids must be a list"]
    unknown = [s for s in support if s not in chunk_ids and s.split(":", 1)[0] not in absent]
    if unknown:
        errs.append(f"unknown support chunk ids: {unknown}")
    if set(support) & set(gold):
        errs.append(f"support_chunk_ids repeat gold ids: {sorted(set(support) & set(gold))}")
    if q["type"] == "version" and q["enrollment_date"] is None:
        errs.append("version questions need an enrollment_date")
    return errs


def validate_file(path: Path, chunk_ids: set[str]) -> tuple[list[dict], list[str]]:
    questions, problems = [], []
    seen: set[tuple[str, str]] = set()
    with path.open(encoding="utf-8") as f:
        lines = f.readlines()
    for n, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            q = json.loads(line)
        except json.JSONDecodeError as e:
            problems.append(f"line {n}: invalid JSON ({e})")
            continue
        for err in validate_question(q, chunk_ids):
            problems.append(f"line {n} ({q.get('qid')}/{q.get('lang')}): {err}")
        key = (q.get("qid"), q.get("lang"))
        if key in seen:
            problems.append(f"line {n}: duplicate qid+lang {key}")
        seen.add(key)
        questions.append(q)

    # The language versions of one qid must agree on everything but the text.
    by_qid: dict[str, list[dict]] = {}
    for q in questions:
        by_qid.setdefault(q.get("qid"), []).append(q)
    shared = ("type", "enrollment_date", "switched_to_new_po", "gold_chunk_ids", "gold_match", "support_chunk_ids")
    for qid, versions in by_qid.items():
        for k in shared:
            if len({json.dumps(v.get(k), sort_keys=True) for v in versions}) > 1:
                problems.append(f"{qid}: language versions disagree on '{k}'")
    return questions, problems


def is_private(q: dict) -> bool:
    return q.get("source") in PRIVATE_SOURCES


def default_question_files() -> list[Path]:
    return ([PUBLIC_QUESTIONS, ADDENDUM_QUESTIONS] + ([PRIVATE_QUESTIONS] if PRIVATE_QUESTIONS.exists() else []))


def _is_local(path: Path) -> bool:
    try:
        path.resolve().relative_to(LOCAL.resolve())
        return True
    except ValueError:
        return False


def validate_files(paths: list[Path], chunk_ids: set[str]) -> tuple[list[dict], list[str]]:
    """validate_file for each path, plus: qids unique across files, private
    questions only in files under data/local/."""
    questions, problems, owner = [], [], {}
    for path in paths:
        qs, probs = validate_file(path, chunk_ids)
        problems += [f"{path.name}: {p}" for p in probs]
        local = _is_local(path)
        for q in qs:
            if is_private(q) and not local:
                problems.append(f"{path.name}: {q.get('qid')}/{q.get('lang')} is a {q['source']} question "
                                f"in a public file; move it to {PRIVATE_QUESTIONS.relative_to(ROOT)}")
        for qid in {q.get("qid") for q in qs}:
            if qid in owner and owner[qid] != path:
                problems.append(f"{qid} appears in both {owner[qid].name} and {path.name}")
            owner.setdefault(qid, path)
        questions += qs
    return questions, problems


def summary(questions: list[dict]) -> str:
    qids = {q["qid"] for q in questions}
    langs = Counter(q["lang"] for q in questions)
    first = {}
    for q in questions:
        first.setdefault(q["qid"], q)
    types = Counter(q["type"] for q in first.values())
    sources = Counter(q["source"] for q in first.values())
    return (f"{len(questions)} rows, {len(qids)} questions | langs {dict(langs)} | "
            f"types {dict(types)} | sources {dict(sources)}")


def find(terms: list[str], chunks: dict[str, dict], limit: int = 15) -> list[dict]:
    """Chunks containing ALL terms (case-insensitive) in title or text."""
    terms = [t.lower() for t in terms]
    hits = []
    for c in chunks.values():
        hay = f"{c.get('paragraph_title') or ''} {c['text']}".lower()
        if all(t in hay for t in terms):
            hits.append(c)
    return hits[:limit]


WORD_RE = re.compile(r"[a-zäöüß]{4,}")
STOPWORDS = {
    # en
    "what", "when", "where", "which", "with", "that", "this", "there", "have", "does", "from",
    "into", "will", "would", "your", "they", "them", "then", "than", "also", "just", "still",
    "only", "much", "many", "more", "need", "about", "after", "before", "other", "same",
    # de
    "eine", "einen", "einem", "einer", "ich", "mich", "mir", "kann", "darf", "muss", "wird",
    "werden", "wenn", "dann", "auch", "noch", "oder", "nicht", "wie", "viele", "für", "mit",
    "dass", "sind", "habe", "ist", "das", "der", "die", "den", "dem", "des", "von", "bei",
    "nach", "zum", "zur", "über", "unter", "aus", "ein", "und", "auf", "hat", "haben",
}


def content_words(text: str) -> set[str]:
    return {w for w in WORD_RE.findall(text.lower()) if w not in STOPWORDS}


def gold_overlap(q: dict, chunks: dict[str, dict]) -> tuple[set[str], float] | None:
    """Words (>= 4 letters, no stopwords) the question shares with its gold chunks.

    The German questions must not simply copy statute vocabulary (Wahlmodul,
    Prüfungsausschuss, ...), otherwise German retrieval looks easier than it is.
    Not defined for Chinese (no shared words with German text) or refusals.
    """
    if q["lang"] == "zh" or not q["gold_chunk_ids"]:
        return None
    words = content_words(q["text"])
    if not words:
        return set(), 0.0
    gold = set()
    for g in q["gold_chunk_ids"]:
        if g in chunks:
            gold |= content_words(chunks[g]["text"])
    shared = words & gold
    return shared, len(shared) / len(words)


def overlap_report(questions: list[dict], chunks: dict[str, dict]) -> str:
    lines, by_lang = [], {}
    for q in questions:
        r = gold_overlap(q, chunks)
        if r is None:
            continue
        shared, ratio = r
        by_lang.setdefault(q["lang"], []).append(ratio)
        if shared:
            lines.append(f"  {q['qid']}/{q['lang']} {ratio:.2f} {sorted(shared)}")
    head = ["mean question↔gold word overlap: "
            + ", ".join(f"{k} {sum(v) / len(v):.3f} (n={len(v)})" for k, v in sorted(by_lang.items()))]
    return "\n".join(head + lines)


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in ("validate", "find", "overlap") or (argv[0] == "find" and len(argv) < 2):
        print(__doc__)
        return 2
    chunks = load_corpus()
    if not chunks:
        print("no chunks — run src/parse_po.py and src/parse_extra.py first", file=sys.stderr)
        return 1
    if argv[0] == "find":
        for c in find(argv[1:], chunks):
            snippet = re.sub(r"\s+", " ", c["text"])[:160]
            print(f"{c['chunk_id']}\n    {c['citation']}\n    {snippet}\n")
        return 0
    paths = [Path(a) for a in argv[1:]] or default_question_files()
    questions, problems = validate_files(paths, set(chunks))
    if argv[0] == "overlap":
        print(overlap_report(questions, chunks))
        return 0
    print(summary(questions) if questions else "no questions")
    for p in problems:
        print("  ERROR", p)
    print("OK" if not problems else f"{len(problems)} problem(s)")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
