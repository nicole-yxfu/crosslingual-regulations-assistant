"""Automatic answer metrics (W4). No LLM, no human: everything here is computed.

    python src/eval_answer.py --split dev
    python src/eval_answer.py --split test               # -> results/answers/<deployment>_open_test_summary.md
    python src/eval_answer.py --split test --closed-book

Per answer:

  refused        answerable == false
  cited          chunk ids the answer cites. Open book: the passage numbers mapped
                 to the retrieved chunks. Closed book: "§ 19 Abs. 2 PO M.Sc. CL 2024"
                 parsed and looked up in the corpus.
  fabricated     closed book only: a cited § / Abs. that does not exist in that PO
  quote_ok       the quote occurs verbatim in the cited chunk (whitespace, quote
                 marks and dashes normalised). Open book only: closed-book quotes are
                 checked against the chunk the citation names.
  precision      share of citations that are in gold ∪ support (support = other
                 text the reviewed expected answer cites, see README)
  gold_cited     at least one gold chunk cited (all of them for gold_match "all")
  lang_ok        language of `answer` (langdetect) == language of the question

Aggregates: refusal accuracy on refusal questions, split into v1 (out-of-domain)
and the v1.1 hard in-domain addendum; false-refusal rate on answerable
questions; citation metrics over answered, answerable questions; language
consistency over all answers; cost and latency. WhatsApp questions enter only
as aggregate numbers.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

from answer import ANSWERS, load_answers, load_split
from eval_questions import ADDENDUM_QUESTIONS, load_corpus
from evaluate import EVAL_AS_OF
from llm import DEFAULT_DEPLOYMENT, load_env, prices
from versions import PO_2017, PO_2024, get_applicable_po

LANG_ORDER = ["zh", "en", "de"]
# W5 source-conflict check: does the answer name the unofficial / outdated source? (keyword
# heuristic, spot-read; the reference answers say the guide follows PO 2017)
NAMES_CONFLICT = re.compile(r"指南|学长|guide|Leitfaden|outdated|veraltet|überholt|older|旧|2017|2020", re.I)
CITE_RE = re.compile(r"§\s*(\d+)\s*(?:Abs(?:atz|\.)?\s*(\d+))?", re.I)


def norm(text: str) -> str:
    text = text.replace("­", "")                                   # soft hyphen from the PDF
    text = re.sub(r"[„“”\"«»‚‘’']", "'", text)
    text = re.sub(r"[–—‑]", "-", text)
    return " ".join(text.split()).strip(" .…").lower()


def parse_citation(citation: str, applicable: str, corpus: dict[str, dict]) -> tuple[str | None, bool]:
    """'§ 19 Abs. 2 PO M.Sc. CL 2024' -> (chunk id or None, exists). The PO is the one
    named (2017 / 2024); without a year, the applicable one."""
    m = CITE_RE.search(citation or "")
    if not m:
        return None, False
    doc = PO_2017 if "2017" in citation else PO_2024 if "2024" in citation else applicable
    para, absatz = m.group(1), m.group(2)
    cid = f"{doc}:§{para}:Abs{absatz}" if absatz else f"{doc}:§{para}"
    if cid in corpus:
        return cid, True
    if not absatz:                       # "§ 19" without Abs.: exists if any Absatz of § 19 does
        hits = [c for c in corpus if c.startswith(f"{doc}:§{para}:")]
        return (hits[0] if hits else None), bool(hits)
    return None, False


CITATION_NOISE = re.compile(r"§+\s*\d+[a-z]?(\s*Abs(atz|\.)?\s*\d+)?(\s*Satz\s*\d+)?|PO M\.\s*Sc\.\s*CL\s*\d{4}|\bPO\b")


QUOTED = re.compile(r"[„“”\"«»‚‘’'「『]([^„“”\"«»‚‘’'」』]{12,})[“”\"«»‘’'」』]")


def copies_passage(answer: str, passages: list[str], n: int = 6) -> bool:
    """Does the answer text contain >= n consecutive words copied from a passage?
    Rule 2 keeps German quotations out of `answer` (they belong in `citations`)."""
    words = re.findall(r"[A-Za-zÄÖÜäöüß0-9][\w\-]*", answer)
    hay = " ".join(norm(" ".join(re.findall(r"[A-Za-zÄÖÜäöüß0-9][\w\-]*", p))) for p in passages)
    return any(norm(" ".join(words[i:i + n])) in hay for i in range(len(words) - n + 1))


def _lang_en_de(text: str) -> str | None:
    from langdetect import DetectorFactory, detect_langs
    from langdetect.lang_detect_exception import LangDetectException

    DetectorFactory.seed = 0
    try:
        probs = {p.lang: p.prob for p in detect_langs(text)}
    except LangDetectException:
        return None
    return max(("en", "de"), key=lambda lang: probs.get(lang, 0.0)) if {"en", "de"} & set(probs) else None


def detect_lang(text: str) -> str | None:
    """zh / en / de of an answer. Chinese is decided by the share of CJK characters
    (langdetect calls short Chinese text Korean, and German terms in it German);
    otherwise langdetect decides between English and German only, after removing
    citations such as "§ 17 Abs. 2 PO M.Sc. CL 2024"."""
    from langdetect import DetectorFactory, detect_langs
    from langdetect.lang_detect_exception import LangDetectException

    text = QUOTED.sub(" ", text)          # quotations are German by design; judge the answer's own words
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return None
    if sum("\u4e00" <= ch <= "\u9fff" for ch in letters) / len(letters) >= 0.2:
        return "zh"
    DetectorFactory.seed = 0
    try:
        probs = {p.lang: p.prob for p in detect_langs(CITATION_NOISE.sub(" ", text))}
    except LangDetectException:
        return None
    return max(("en", "de"), key=lambda lang: probs.get(lang, 0.0)) if {"en", "de"} & set(probs) else None


def quote_in(quote: str, text: str) -> bool:
    """Verbatim after normalisation; an omission marked "..." is allowed if every
    part occurs, in order."""
    parts = [p for p in (norm(x) for x in re.split(r"\.\.\.|…|\[\.\.\.\]", quote)) if p]
    hay, pos = norm(text), 0
    for p in parts:
        pos = hay.find(p, pos)
        if pos < 0:
            return False
        pos += len(p)
    return bool(parts)


def addendum_qids() -> set[str]:
    if not ADDENDUM_QUESTIONS.exists():
        return set()
    with ADDENDUM_QUESTIONS.open(encoding="utf-8") as f:
        return {json.loads(line)["qid"] for line in f if line.strip()}


def score(row: dict, q: dict, corpus: dict[str, dict], addendum: frozenset[str] = frozenset()) -> dict:
    out = row["output"]
    refused = not out["answerable"]
    applicable = get_applicable_po(q["enrollment_date"], q["switched_to_new_po"], as_of=EVAL_AS_OF).doc_id
    cited, quote_ok, fabricated, unseen = [], [], 0, 0
    for c in out["citations"]:
        if row["mode"] == "open":
            cid = row["retrieved"][c["passage"] - 1]
        elif row["mode"] == "agent":           # cites a chunk id; it must exist and a tool must have returned it
            cid = c.get("chunk_id") if c.get("chunk_id") in corpus else None
            fabricated += cid is None
            unseen += bool(cid) and cid not in (row["retrieved"] or [])
        else:
            cid, exists = parse_citation(c["citation"], applicable, corpus)
            fabricated += not exists
        cited.append(cid)
        quote_ok.append(bool(cid) and quote_in(c["quote"], corpus[cid]["text"]))
    gold, support = set(q["gold_chunk_ids"]), set(q.get("support_chunk_ids", []))
    valid = [c for c in cited if c]
    if q["gold_match"] == "all":
        gold_cited = bool(gold) and gold <= set(valid)
    else:
        gold_cited = bool(gold & set(valid))
    return {"qid": q["qid"], "lang": q["lang"], "source": q["source"], "type": q["type"],
            "addendum": q["qid"] in addendum,
            "refused": refused, "n_cited": len(cited), "content_filtered": bool(row.get("content_filtered")),
            # was any gold chunk among the passages? (open book) - tells a retrieval miss from a model refusal
            "gold_in_passages": row["mode"] in ("open", "agent") and bool(gold & set(row["retrieved"] or [])),
            "cited_unseen": unseen, "n_tool_calls": row.get("n_tool_calls"), "hit_limit": row.get("hit_limit"),
            "precision": (sum(c in gold | support for c in valid) / len(cited)) if cited else None,
            "gold_cited": gold_cited, "quote_ok": quote_ok, "fabricated": fabricated,
            # None when the answer text is empty (closed-book refusals often are)
            "lang_ok": (detect_lang(out["answer"]) == q["lang"]) if out["answer"].strip() else None,
            "german_quote_in_answer": (copies_passage(out["answer"], [corpus[c]["text"] for c in row["retrieved"]
                                                                      if c in corpus])
                                       if q["lang"] != "de" and row["mode"] == "open" else None),
            # W5: version questions cite only the applicable PO (the other version may appear only as
            # PO 2024 § 30); source-conflict questions follow the binding PO and name the other source
            "version_ok": (not refused and not any(c and c.split(":")[0] in (PO_2017, PO_2024) and
                                                   c.split(":")[0] != applicable and not c.startswith(f"{PO_2024}:§30")
                                                   for c in cited)) if q["type"] == "version" else None,
            "follows_po": (not refused and any(c and c.startswith(applicable + ":") for c in cited))
            if q["type"] == "source_conflict" else None,
            "names_conflict": bool(NAMES_CONFLICT.search(out["answer"])) if q["type"] == "source_conflict" else None,
            "tokens": (row["prompt_tokens"], row["completion_tokens"]), "latency_s": row["latency_s"]}


def rate(xs: list[bool]) -> str:
    return f"{sum(xs) / len(xs):.3f} ({sum(xs)}/{len(xs)})" if xs else "–"


def mean(xs: list[float]) -> str:
    return f"{sum(xs) / len(xs):.3f}" if xs else "–"


def metric_rows(scored: list[dict]) -> dict[str, str]:
    refusal_q = [s for s in scored if s["type"] == "refusal"]
    answerable = [s for s in scored if s["type"] != "refusal"]
    answered = [s for s in answerable if not s["refused"]]
    quotes = [ok for s in answered for ok in s["quote_ok"]]
    return {
        "refusal accuracy (v1, out-of-domain)": rate([s["refused"] for s in refusal_q if not s["addendum"]]),
        "refusal accuracy (v1.1, hard in-domain)": rate([s["refused"] for s in refusal_q if s["addendum"]]),
        "false refusals (answerable questions)": rate([s["refused"] for s in answerable]),
        "… of which blocked by the Azure content filter": rate([s.get("content_filtered", False)
                                                                for s in answerable if s["refused"]]),
        "… of which gold was in the passages": rate([s["gold_in_passages"] for s in answerable if s["refused"]]),
        "gold cited (answered)": rate([s["gold_cited"] for s in answered]),
        "citation precision, gold ∪ support (answered)": mean([s["precision"] for s in answered
                                                                if s["precision"] is not None]),
        "answered without any citation": rate([s["n_cited"] == 0 for s in answered]),
        "quotes found verbatim in the cited chunk": rate(quotes),
        "fabricated § (citations)": rate([True] * sum(s["fabricated"] for s in answered)
                                        + [False] * sum(s["n_cited"] - s["fabricated"] for s in answered)),
        "agent: tool calls per question (mean)": mean([s["n_tool_calls"] for s in scored
                                                       if s.get("n_tool_calls") is not None]),
        "agent: stopped at the tool-call limit": rate([bool(s["hit_limit"]) for s in scored
                                                      if s.get("hit_limit") is not None]),
        "agent: citations of chunks no tool returned": rate([True] * sum(s.get("cited_unseen", 0) for s in scored)
                                                           + [False] * sum(s["n_cited"] - s.get("cited_unseen", 0)
                                                                           for s in scored)),
        "answer in the question's language (non-empty answers)": rate([s["lang_ok"] for s in scored
                                                                      if s["lang_ok"] is not None]),
        "version questions: cite only the applicable PO (W5)": rate(
            [s["version_ok"] for s in scored if s.get("version_ok") is not None]),
        "source conflicts: follow the binding PO (W5)": rate(
            [s["follows_po"] for s in scored if s.get("follows_po") is not None]),
        "source conflicts: name the guide / outdated rule (W5, keywords)": rate(
            [s["names_conflict"] for s in scored if s.get("names_conflict") is not None]),
        "German quotation inside the answer text (zh/en; rule 2)": rate(
            [s["german_quote_in_answer"] for s in scored if s.get("german_quote_in_answer") is not None]),
    }


def report(scored: list[dict], title: str, price_in: float, price_out: float) -> str:
    groups = {"all": scored}
    for lang in LANG_ORDER:
        groups[lang] = [s for s in scored if s["lang"] == lang]
    for src in sorted({s["source"] for s in scored}):
        groups[src] = [s for s in scored if s["source"] == src]
    table = {g: metric_rows(rows) for g, rows in groups.items()}
    names = list(next(iter(table.values())))
    lines = [f"# {title}", "", f"{len(scored)} answers.", "",
             "| metric | " + " | ".join(groups) + " |", "|---" * (len(groups) + 1) + "|"]
    for n in names:
        lines.append(f"| {n} | " + " | ".join(table[g][n] for g in groups) + " |")
    by_type = defaultdict(list)
    for s in scored:
        by_type[s["type"]].append(s)
    lines += ["", "By question type (answerable types: gold cited among answered; refusal: refused):", "",
              "| type | n | refused | gold cited (answered) |", "|---|---|---|---|"]
    for t, rows in sorted(by_type.items()):
        answered = [s for s in rows if not s["refused"]]
        lines.append(f"| {t} | {len(rows)} | {rate([s['refused'] for s in rows])} | "
                     f"{rate([s['gold_cited'] for s in answered]) if t != 'refusal' else '–'} |")
    tin = sum(s["tokens"][0] for s in scored)
    tout = sum(s["tokens"][1] for s in scored)
    cost = (tin * price_in + tout * price_out) / 1e6
    lat = sorted(s["latency_s"] for s in scored)
    lines += ["", f"Cost: {tin} prompt + {tout} completion tokens ≈ ${cost:.3f} "
              f"(${cost / max(len(scored), 1):.4f} per answer, list prices {price_in}/{price_out} USD per 1M, "
              f"Azure unverified). "
              f"Latency p50 {lat[len(lat) // 2]:.1f} s (cached answers keep their original latency)."]
    if any(s["source"] == "whatsapp_group" for s in scored):
        lines += ["", "whatsapp_group: questions kept out of this repository; aggregate numbers only."]
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--split", choices=["dev", "test", "all"], default="dev")
    p.add_argument("--closed-book", action="store_true")
    p.add_argument("--deployment", default=None)
    p.add_argument("--allow-drafts", action="store_true")
    p.add_argument("--retrieval", default=None, help="r1 or r2 (default: answer.py's default)")
    p.add_argument("--questions", type=Path, nargs="*", default=None,
                   help="question files instead of the eval set (e.g. the WhatsApp holdout); "
                        "the summary is named after the file")
    p.add_argument("--agent", action="store_true", help="score the agent's answers (src/agent.py traces)")
    p.add_argument("--type", default=None, help="only questions of this type, e.g. multi_step")
    args = p.parse_args(argv)
    env = load_env()
    deployment = args.deployment or env.get("AZURE_OPENAI_DEPLOYMENT", DEFAULT_DEPLOYMENT)
    mode = "closed" if args.closed_book else "open"
    from answer import DEFAULT_RETRIEVAL, build_prompt, prompt_hash, retrieve
    from retrieval import load_chunks

    questions = load_split(args.split, args.allow_drafts, args.questions)
    if args.type:
        questions = [q for q in questions if q["type"] == args.type]
    if args.questions:
        args.split = args.questions[0].stem
    corpus = load_corpus()
    answers = load_answers(deployment, mode)
    chunks_by_id = {c["chunk_id"]: c for c in load_chunks()}
    retrieval = args.retrieval or DEFAULT_RETRIEVAL
    retrieved = None if args.closed_book else retrieve(questions, list(chunks_by_id.values()), retrieval)
    if not args.closed_book and retrieval != "r1":
        mode = f"open-{retrieval}"
    if args.agent:
        from agent import agent_hash, load_traces
        answers, mode = load_traces(deployment), "agent"
    scored, missing = [], []
    for q in questions:
        if args.agent:
            row = answers.get((q["qid"], q["lang"], agent_hash(q)))
        else:
            ids = None if args.closed_book else retrieved[(q["qid"], q["lang"])]
            h = prompt_hash(*build_prompt(q, None if ids is None else [chunks_by_id[c] for c in ids]))
            row = answers.get((q["qid"], q["lang"], h))
        if row is None:
            missing.append(f"{q['qid']}/{q['lang']}")
            continue
        scored.append(score(row, q, corpus, frozenset(addendum_qids())))
    if missing:
        raise SystemExit(f"{len(missing)} answers missing for the current prompt (e.g. {missing[:3]}): "
                         f"run src/answer.py run --split {args.split}" + (" --closed-book" if args.closed_book else ""))
    setting = "agent" if args.agent else "closed book" if args.closed_book else f"open book, retrieval {retrieval}"
    title = f"Answers: {deployment}, {setting}, {args.split} split" + (f", {args.type} only" if args.type else "")
    text = report(scored, title, *prices(deployment, env))
    if args.type:
        args.split = f"{args.split}_{args.type}"
    out = ANSWERS / f"{deployment}_{mode}_{args.split}_summary.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    with (ANSWERS / f"{deployment}_{mode}_{args.split}_scores.jsonl").open("w", encoding="utf-8") as f:
        for s in scored:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")
    print(text)
    print(f"-> {out.relative_to(Path(__file__).resolve().parent.parent)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
