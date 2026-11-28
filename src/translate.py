"""Translate Chinese / English questions into German before BM25 (W3 methods).

    python src/translate.py data/eval/examples.jsonl --variant plain
    python src/translate.py data/eval/examples.jsonl --variant glossary

Two variants:
  plain     "translate this student question into German"
  glossary  same, plus the glossary entries whose zh / en wording occurs in the
            question, e.g. 选修课 -> Wahlmodul, so the translation uses the
            statute's term instead of an everyday word (Wahlfach) BM25 can't match.

German questions are passed through unchanged (no call).

Translations are cached in data/translations/<deployment>_<variant>.jsonl, keyed
by question id, language and a hash of the exact prompt (question text plus any
glossary terms): re-running costs nothing, and editing a question or a glossary
entry re-translates only the questions it affects. The cache is committed, so
retrieval results can be reproduced without the API. Translations of private
(WhatsApp) questions go to data/local/translations/ instead, which is gitignored.

    python src/translate.py --variant glossary     # public + private question files
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GLOSSARY = ROOT / "data" / "glossary.csv"
CACHE_DIR = ROOT / "data" / "translations"
LOCAL_CACHE_DIR = ROOT / "data" / "local" / "translations"
VARIANTS = ("plain", "glossary")

SYSTEM_PLAIN = ("Translate the university student's question into German. Keep the meaning "
                "exactly and do not add information or explanations. Output only the German question.")
SYSTEM_GLOSSARY = SYSTEM_PLAIN + (" Where the question refers to one of the listed concepts, use the "
                                  "given German term from the examination regulations.")


def load_glossary(path: Path = GLOSSARY) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _phrases(cell: str) -> list[str]:
    return [p.strip() for p in (cell or "").split(";") if p.strip() and p.strip() != "—"]


def match_terms(text: str, lang: str, glossary: list[dict]) -> list[tuple[str, str]]:
    """Glossary entries whose zh / en wording occurs in the question: [(phrase, de)].

    Chinese phrases need >= 2 characters (a bare 课 'course' would match almost
    every question); English phrases match on word boundaries, case-insensitive.
    """
    hits, seen = [], set()
    cols = ("zh", "zh_student") if lang == "zh" else ("en_official", "en_student")
    for row in glossary:
        de = re.sub(r"\s*\(.*?\)", "", row["de"]).strip()  # "Prüfungsordnung (PO)" -> "Prüfungsordnung"
        for col in cols:
            for p in _phrases(row.get(col, "")):
                if lang == "zh":
                    found = len(p) >= 2 and p in text
                else:
                    found = re.search(rf"(?<!\w){re.escape(p)}(?!\w)", text, re.IGNORECASE) is not None
                if found and de not in seen:
                    hits.append((p, de))
                    seen.add(de)
    return hits


def build_prompt(text: str, lang: str, variant: str, glossary: list[dict]) -> tuple[str, str, list]:
    if variant == "plain":
        return SYSTEM_PLAIN, text, []
    terms = match_terms(text, lang, glossary)
    if not terms:
        return SYSTEM_PLAIN, text, []
    listing = "\n".join(f"- {p} → {de}" for p, de in terms)
    return SYSTEM_GLOSSARY, f"Terms:\n{listing}\n\nQuestion:\n{text}", terms


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def cache_path(deployment: str, variant: str, private: bool = False) -> Path:
    return (LOCAL_CACHE_DIR if private else CACHE_DIR) / f"{deployment}_{variant}.jsonl"


def load_caches(deployment: str, variant: str) -> dict:
    """Public and private cache merged for lookup (keys never collide: qids are unique)."""
    return {**load_cache(cache_path(deployment, variant)), **load_cache(cache_path(deployment, variant, True))}


def prompt_key(q: dict, variant: str, glossary: list[dict]) -> tuple[tuple[str, str, str], tuple]:
    """Cache key: changes whenever the prompt sent to the model would change."""
    system, user, terms = build_prompt(q["text"], q["lang"], variant, glossary)
    return (q["qid"], q["lang"], text_hash(system + "\n" + user)), (system, user, terms)


def load_cache(path: Path) -> dict[tuple[str, str, str], dict]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    # later lines win, so a re-translation appended to the file replaces the old one
    return {(r["qid"], r["lang"], r["prompt_hash"]): r for r in rows if "prompt_hash" in r}


def translate_questions(questions: list[dict], variant: str, llm, cache: dict,
                        glossary: list[dict]) -> tuple[dict[tuple[str, str], str], list[dict]]:
    """Return {(qid, lang): german text} and the newly translated cache rows."""
    out, new = {}, []
    for q in questions:
        if q["lang"] == "de":
            out[(q["qid"], "de")] = q["text"]
            continue
        key, (system, user, terms) = prompt_key(q, variant, glossary)
        if key not in cache:
            from llm import ContentFiltered
            try:
                text_de, filtered = llm.chat(system, user, effort="low"), False
            except ContentFiltered:   # e.g. a student mentioning illness: search with the question as asked
                text_de, filtered = q["text"], True
            row = {"qid": q["qid"], "lang": q["lang"], "prompt_hash": key[2], "variant": variant,
                   "model": llm.deployment, "source_text": q["text"], "text_de": text_de,
                   "glossary_terms": [f"{p} → {de}" for p, de in terms], "content_filtered": filtered}
            cache[key] = row
            new.append(row)
        out[(q["qid"], q["lang"])] = cache[key]["text_de"]
    return out, new


def load_translations(deployment: str, variant: str, questions: list[dict]) -> dict[tuple[str, str], str]:
    """Cached translations only (no API). Missing ones are an error: run translate.py first."""
    cache = load_caches(deployment, variant)   # public + private (WhatsApp) cache
    glossary = load_glossary()
    out, missing = {}, []
    for q in questions:
        if q["lang"] == "de":
            out[(q["qid"], "de")] = q["text"]
            continue
        hit = cache.get(prompt_key(q, variant, glossary)[0])
        if hit:
            out[(q["qid"], q["lang"])] = hit["text_de"]
        else:
            missing.append(f"{q['qid']}/{q['lang']}")
    if missing:
        raise SystemExit(f"{len(missing)} question(s) not translated with '{variant}' yet "
                         f"(e.g. {missing[:3]}): run src/translate.py first")
    return out


def main(argv: list[str]) -> int:
    from llm import LLM

    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("questions", type=Path, nargs="*",
                   help="question files (default: public file + private WhatsApp file if present)")
    p.add_argument("--variant", choices=VARIANTS, required=True)
    args = p.parse_args(argv)

    from eval_questions import default_question_files, is_private
    questions = []
    for path in args.questions or default_question_files():
        with path.open(encoding="utf-8") as f:
            questions += [json.loads(line) for line in f if line.strip()]
    private_qids = {q["qid"] for q in questions if is_private(q)}
    llm = LLM.from_env()
    cache = load_caches(llm.deployment, args.variant)
    _, new = translate_questions(questions, args.variant, llm, cache, load_glossary())
    for private in (False, True):
        rows = [r for r in new if (r["qid"] in private_qids) == private]
        if rows:
            path = cache_path(llm.deployment, args.variant, private)
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as f:
                for row in rows:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(f"{len(rows)} new -> {path.relative_to(ROOT)}")
    for row in new:
        if row["qid"] in private_qids:
            continue  # private question text is not echoed
        terms = f"   [{'; '.join(row['glossary_terms'])}]" if row["glossary_terms"] else ""
        print(f"{row['qid']}/{row['lang']}: {row['text_de']}{terms}")
    print(f"{len(new)} new translation(s), {len(questions) - len(new)} cached or German | {llm.usage}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
