"""Review the evaluation questions in a spreadsheet instead of raw JSONL.

    python scripts/review_sheet.py export                 # -> data/local/review/questions_v0_review.csv
                                                          #    (public file + private WhatsApp file)
    python scripts/review_sheet.py import                 # sheet -> data/eval/questions_v1.jsonl
    python scripts/review_sheet.py import --dry-run       # show what would change, write nothing

One row per question: zh / en / de side by side, gold chunk ids with the German
text they point to, the expected answer, and (for WhatsApp questions) what the
group answered. Fill in `status` per row:

    ok        fine as it is (edits in the row are applied anyway)
    changed   I edited something in this row
    drop      remove the question in all three languages
    (empty)   not reviewed yet: the row is left untouched

Editable columns: zh, en, de, gold_chunk_ids (one per line), gold_match,
support_chunk_ids (one per line: other corpus text the answer cites),
expected_answer, status, comment. Everything else is for reading only.

The CSV is UTF-8 with BOM so that Excel and Numbers show Chinese and German
correctly. When saving from Excel choose "CSV UTF-8"; Numbers: Export To > CSV
(Unicode UTF-8). Import reads columns by name, so the column order may change.

Import validates the result (src/eval_questions.py) before writing; on any
error nothing is written. Reviewed questions lose the "not yet reviewed" mark,
which is what lets src/evaluate.py run on them.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from eval_questions import default_question_files, load_corpus, validate_files  # noqa: E402

SHEET = ROOT / "data" / "local" / "review" / "questions_v0_review.csv"
LANGS = ("zh", "en", "de")
DRAFT_MARK = "not yet reviewed"
STATUSES = {"", "ok", "changed", "drop"}
COLUMNS = ["qid", "type", "source", "source_ref", "enrollment_date", "switched_to_new_po",
           "zh", "en", "de", "gold_chunk_ids", "gold_match", "gold_text",
           "support_chunk_ids", "support_text",
           "expected_answer", "chat_answer", "status", "comment"]
# Whole Absätze: a cut-off hid the LBP and resit exceptions at the end of § 17 Abs. 1.
# Only the long Anlage tables are shortened.
GOLD_EXCERPT = 3000


def load_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def group_by_qid(rows: list[dict]) -> dict[str, dict[str, dict]]:
    out: dict[str, dict[str, dict]] = {}
    for r in rows:
        out.setdefault(r["qid"], {})[r["lang"]] = r
    return out


def original(versions: dict[str, dict]) -> dict:
    """The language version the question was written in (not a drafted translation)."""
    for r in versions.values():
        if "version drafted by Claude" not in (r.get("notes") or ""):
            return r
    return next(iter(versions.values()))


def chat_answer(notes: str) -> str:
    for part in (notes or "").split("; "):
        if part.startswith(("group answer", "group ", "student claim")):
            return part
    return ""


def gold_text(ids: list[str], corpus: dict[str, dict]) -> str:
    parts = []
    for g in ids:
        c = corpus.get(g)
        if c is None:
            parts.append(f"[{g}] ??? unknown id")
            continue
        text = " ".join(c["text"].split())
        more = " …" if len(text) > GOLD_EXCERPT else ""
        parts.append(f"[{c['citation']}]\n{text[:GOLD_EXCERPT]}{more}")
    return "\n\n".join(parts)


def to_sheet_rows(rows: list[dict], corpus: dict[str, dict]) -> list[dict]:
    sheet = []
    for qid, versions in group_by_qid(rows).items():
        o = original(versions)
        sheet.append({
            "qid": qid, "type": o["type"], "source": o["source"], "source_ref": o.get("source_ref", ""),
            "enrollment_date": o["enrollment_date"] or "",
            "switched_to_new_po": "" if o["switched_to_new_po"] is None else str(o["switched_to_new_po"]).lower(),
            **{lang: versions[lang]["text"] if lang in versions else "" for lang in LANGS},
            "gold_chunk_ids": "\n".join(o["gold_chunk_ids"]), "gold_match": o["gold_match"],
            "gold_text": gold_text(o["gold_chunk_ids"], corpus),
            "support_chunk_ids": "\n".join(o.get("support_chunk_ids", [])),
            "support_text": gold_text(o.get("support_chunk_ids", []), corpus),
            "expected_answer": o.get("expected_answer", ""), "chat_answer": chat_answer(o.get("notes", "")),
            # already reviewed questions come back as "ok" so a re-export shows progress
            "status": "" if any(DRAFT_MARK in (v.get("notes") or "") for v in versions.values()) else "ok",
            "comment": "",
        })
    return sheet


def mark_reviewed(notes: str, today: str, comment: str) -> str:
    notes = (notes or "").replace(DRAFT_MARK, f"reviewed {today}")
    # the sheet keeps earlier batches' statuses, so a row can be imported twice
    if comment and f"reviewer: {comment}" not in notes:
        notes += f"; reviewer: {comment}"
    return notes


def apply_review(rows: list[dict], sheet: list[dict], today: str) -> tuple[list[dict], dict]:
    """Merge a filled-in sheet into the question rows. Pure: returns new rows + a report."""
    by_qid = group_by_qid([dict(r) for r in rows])
    report = {"ok": [], "changed": [], "drop": [], "edited": [], "comments": [], "errors": []}
    for s in sheet:
        qid = (s.get("qid") or "").strip()
        status = (s.get("status") or "").strip().lower()
        if status not in STATUSES:
            report["errors"].append(f"{qid}: unknown status '{s.get('status')}'")
            continue
        if not status:
            continue
        if qid not in by_qid:
            report["errors"].append(f"{qid}: not in the question file")
            continue
        report[status].append(qid)
        comment = (s.get("comment") or "").strip()
        if comment:
            report["comments"].append(f"{qid}: {comment}")
        if status == "drop":
            del by_qid[qid]
            continue
        gold = [g.strip() for g in (s.get("gold_chunk_ids") or "").replace(",", "\n").splitlines() if g.strip()]
        for lang, r in by_qid[qid].items():
            new = dict(r)
            if (s.get(lang) or "").strip():
                new["text"] = s[lang].strip()
            new["gold_chunk_ids"] = gold
            support = [g.strip() for g in (s.get("support_chunk_ids") or "").replace(",", "\n").splitlines()
                       if g.strip()]
            if support or r.get("support_chunk_ids"):
                new["support_chunk_ids"] = support
            new["gold_match"] = (s.get("gold_match") or r["gold_match"]).strip()
            new["expected_answer"] = (s.get("expected_answer") or "").strip()
            fields = ("text", "gold_chunk_ids", "gold_match", "expected_answer", "support_chunk_ids")
            if any(new.get(k) != r.get(k) for k in fields):
                report["edited"].append(f"{qid}/{lang}: " + ", ".join(k for k in fields if new.get(k) != r.get(k)))
            own_comment = comment if lang == original(by_qid[qid])["lang"] else ""
            new["notes"] = mark_reviewed(r.get("notes", ""), today, own_comment)
            by_qid[qid][lang] = new
    out = [by_qid[qid][lang] for qid in by_qid for lang in LANGS if lang in by_qid[qid]]
    return out, report


def read_sheet(path: Path) -> list[dict]:
    try:
        with path.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            missing = {"qid", "status"} - set(reader.fieldnames or [])
            if missing:
                raise SystemExit(f"sheet is missing columns {sorted(missing)}")
            return list(reader)
    except UnicodeDecodeError:
        raise SystemExit("the sheet is not UTF-8. Save it again as 'CSV UTF-8' (Excel) "
                         "or export to CSV with Unicode UTF-8 (Numbers).")


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cmd", choices=["export", "import"])
    p.add_argument("--questions", type=Path, nargs="*", default=None,
                   help="question files (default: public file + private WhatsApp file if present)")
    p.add_argument("--sheet", type=Path, default=SHEET)
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args(argv)
    corpus = load_corpus()
    paths = args.questions or default_question_files()
    origin, rows = {}, []          # qid -> the file it lives in; each question stays in its file
    for path in paths:
        for r in load_rows(path):
            origin.setdefault(r["qid"], path)
            rows.append(r)

    if args.cmd == "export":
        if args.sheet.exists():
            raise SystemExit(f"{args.sheet} exists — import or move it first, so your edits are not overwritten")
        args.sheet.parent.mkdir(parents=True, exist_ok=True)
        sheet = to_sheet_rows(rows, corpus)
        with args.sheet.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLUMNS, quoting=csv.QUOTE_ALL)
            w.writeheader()
            w.writerows(sheet)
        print(f"{len(sheet)} questions -> {args.sheet}")
        return 0

    new_rows, rep = apply_review(rows, read_sheet(args.sheet), date.today().isoformat())
    for e in rep["errors"]:
        print("  ERROR", e)
    by_file = {path: [r for r in new_rows if origin[r["qid"]] == path] for path in paths}
    tmps = []
    for path, rs in by_file.items():   # validate next to the real file, so the privacy rule applies
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", dir=path.parent, delete=False,
                                         encoding="utf-8") as tmp:
            for r in rs:
                tmp.write(json.dumps(r, ensure_ascii=False) + "\n")
        tmps.append(Path(tmp.name))
    _, problems = validate_files(tmps, set(corpus))
    for tmp in tmps:
        tmp.unlink()
    for prob in problems:
        print("  INVALID", prob)
    print(f"ok {len(rep['ok'])} · changed {len(rep['changed'])} · dropped {len(rep['drop'])} · "
          f"edited fields in {len(rep['edited'])} rows")
    for line in rep["edited"]:
        print("  edit", line)
    for line in rep["comments"]:
        print("  comment", line)
    drafts = sum(DRAFT_MARK in (r.get("notes") or "") for r in new_rows)
    print(f"{drafts} rows still unreviewed")
    if rep["errors"] or problems:
        print("nothing written")
        return 1
    if args.dry_run:
        print("dry run: nothing written")
        return 0
    for path, rs in by_file.items():
        with path.open("w", encoding="utf-8") as f:
            for r in rs:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"-> {path} ({len(rs)} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
