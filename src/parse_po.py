"""Parse Uni Stuttgart Prüfungsordnungen (PDF) into § / Abs. chunks (JSONL).

Why § / Abs. and not fixed-size token windows: a Prüfungsordnung is already
organised into legal units, and a citation like "§ 19 Abs. 2 PO M.Sc. CL 2024"
is exactly what an answer has to point to. One chunk = one Absatz (or one
whole § when it has no numbered Absätze).

Structure the parser relies on (checked on all four POs in data/sources.json):
  * page 1 is a cover sheet; every later page starts with its page number
  * title + table of contents come first, the body starts at "Präambel"
  * § headings sit on their own line ("§ 19 Wiederholung ...") and are numbered
    1, 2, 3, ... — so a heading is only accepted if it is the NEXT expected
    number. That is what keeps in-text references that happen to start a line
    ("§ 10 Abs. 5 entsprechend.") from being mistaken for headings.
  * Absätze start a line with "(1)", "(2)", ... — same sequential rule
  * "Anlage: ..." starts an appendix. CL POs: a module table (kept as raw
    per-page text for now, kind="table"). Informatik PO: appendices with their
    own § 1, § 2, ... (numbering restarts).

Usage:
    python src/parse_po.py            # writes data/processed/po_chunks.jsonl
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "data" / "sources.json"
RAW_DIR = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed" / "po_chunks.jsonl"

PART_RE = re.compile(r"^(I|II|III|IV|V|VI)\.\s+\S")
PARA_RE = re.compile(r"^§\s*(\d+)\s+(.+)$")
ANLAGE_RE = re.compile(r"^Anlage(?:\s*(\d+))?\s*:\s*(.*)$")
ABS_RE = re.compile(r"^\((\d+)\)\s*(.*)$")
MONTHS = ("Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember")
# "1. die Unterlagen …" is a list item; "25. Juli 2019" at a line start is a wrapped date.
LIST_ITEM_RE = re.compile(rf"^(\d+\.(?!\s*(?:{MONTHS})\b)|[a-z]\)|•)\s")
ENTFAELLT_RE = re.compile(r"\s*[\[(]entfällt[\])]\s*$")
SIGNATURE_RE = re.compile(r"^Stuttgart, den\b")
# Words after a line-final hyphen that mean "keep the hyphen": "Studien- und Prüfungsleistungen"
KEEP_HYPHEN_NEXT = {"und", "oder", "bzw.", "sowie"}


@dataclass
class Line:
    raw: str  # as extracted (trailing spaces kept — they matter for de-hyphenation)
    page: int  # 1-based PDF page

    @property
    def text(self) -> str:
        return self.raw.strip()


@dataclass
class Section:
    kind: str  # "preamble" | "paragraph" | "table"
    part: str | None = None  # e.g. "II. Masterprüfung"
    anlage: str | None = None  # e.g. "Anlage 1: Fachspezifische ..." (None = main body)
    number: int | None = None  # § number
    title: str = ""
    lines: list[Line] = field(default_factory=list)


# ---------------------------------------------------------------- text level


def page_lines(raw_page: str, page_no: int) -> list[Line]:
    """Split one page's text into lines and drop the leading page-number line."""
    lines = raw_page.split("\n")
    for i, ln in enumerate(lines):
        if ln.strip():
            if ln.strip().isdigit():
                lines = lines[:i] + lines[i + 1 :]
            break
    return [Line(ln, page_no) for ln in lines]


def join_lines(lines: list[str]) -> str:
    """Join wrapped PDF lines into running text.

    - "Bekannt-" + "machung"   -> "Bekanntmachung"  (hyphen at line end, no space)
    - "ECTS-" + "Credits"      -> "ECTS-Credits"    (compound, capitalised next word)
    - "Studien- " + "und ..."  -> "Studien- und ..." (hyphen kept)
    - numbered / bulleted list items keep their own line
    """
    out = ""
    prev_raw = ""
    for raw in lines:
        s = raw.strip()
        if not s:
            continue
        if not out:
            out = s
        elif LIST_ITEM_RE.match(s):
            out += "\n" + s
        elif (
            prev_raw.endswith("-")
            and not prev_raw.endswith(" -")
            and s.split()[0] not in KEEP_HYPHEN_NEXT
        ):
            if s[:1].islower():
                out = out[:-1] + s  # soft line-break hyphen: "Prüfungsaus-" + "schuss"
            else:
                out += s  # compound hyphen: "ECTS-" + "Credits"
        else:
            out += " " + s
        prev_raw = raw
    out = re.sub(r"[ \t]+", " ", out)
    return out.strip()


def clean_title(title: str) -> tuple[str, bool]:
    """Return (title without the [entfällt] marker, entfällt?)."""
    title = re.sub(r"\s+", " ", title).strip().rstrip(".")
    entfaellt = bool(ENTFAELLT_RE.search(title))
    return ENTFAELLT_RE.sub("", title).strip(), entfaellt


# ------------------------------------------------------------ structure level


def find_body_start(lines: list[Line]) -> int:
    for i, ln in enumerate(lines):
        if ln.text == "Präambel":
            return i
    raise ValueError("no 'Präambel' line found — cannot tell TOC from body")


def parse_toc(lines: list[Line], body_start: int) -> dict[int, str]:
    """§ number -> title as listed in the table of contents (main part only)."""
    toc: dict[int, str] = {}
    for ln in lines[:body_start]:
        m = PARA_RE.match(ln.text)
        if m and int(m.group(1)) not in toc:
            toc[int(m.group(1))] = m.group(2)
    return toc


def is_heading_title(title: str) -> bool:
    """Reject in-text references such as '§ 10 Abs. 5 entsprechend.'"""
    t = title.strip()
    return bool(t) and t[0].isupper() and not t.startswith(("Abs", "Satz", "Nr."))


def split_sections(lines: list[Line]) -> list[Section]:
    sections: list[Section] = []
    current: Section | None = None
    part: str | None = None
    anlage: str | None = None
    expected = 1

    for ln in lines:
        s = ln.text
        if not s:
            if current:
                current.lines.append(ln)
            continue

        if s == "Präambel" and not sections:
            current = Section(kind="preamble", title="Präambel")
            sections.append(current)
            continue

        m_anl = ANLAGE_RE.match(s)
        if m_anl:
            anlage = s.rstrip(".")
            expected = 1  # appendices may restart § numbering
            current = Section(kind="table", part=None, anlage=anlage, title=anlage)
            sections.append(current)
            continue

        if anlage is None and PART_RE.match(s):
            part = s
            continue

        m_para = PARA_RE.match(s)
        if m_para and int(m_para.group(1)) == expected and is_heading_title(m_para.group(2)):
            if current and current.kind == "table" and _text_len(current) < 80:
                # "Anlage N:" header directly followed by its § 1; any short text in
                # between is the wrapped rest of the Anlage title.
                rest = " ".join(ln.text for ln in current.lines if ln.text)
                anlage = f"{anlage} {rest}".strip() if rest else anlage
                sections.pop()
            current = Section(
                kind="paragraph",
                part=part if anlage is None else None,
                anlage=anlage,
                number=expected,
                title=m_para.group(2),
            )
            sections.append(current)
            expected += 1
            continue

        if current is None:
            continue  # stray text before the Präambel
        current.lines.append(ln)

    for sec in sections:
        sec.lines = _cut_signature(sec.lines)
    return sections


def _text_len(sec: Section) -> int:
    return sum(len(ln.text) for ln in sec.lines)


def _cut_signature(lines: list[Line]) -> list[Line]:
    """Drop 'Stuttgart, den ... (Rektor)' that trails the last §."""
    for i, ln in enumerate(lines):
        if SIGNATURE_RE.match(ln.text):
            return lines[:i]
    return lines


def split_absaetze(lines: list[Line]) -> list[tuple[int | None, list[Line]]]:
    """Split a § body into numbered Absätze. No '(1)' -> one unnumbered block."""
    blocks: list[tuple[int | None, list[Line]]] = []
    current: list[Line] = []
    current_no: int | None = None
    expected = 1
    for ln in lines:
        m = ABS_RE.match(ln.text)
        if m and int(m.group(1)) == expected:
            if current and any(x.text for x in current):
                blocks.append((current_no, current))
            current_no, current = expected, [Line(m.group(2), ln.page)]
            expected += 1
        else:
            current.append(ln)
    if current and any(x.text for x in current):
        blocks.append((current_no, current))
    return blocks


# ---------------------------------------------------------------- doc level


def read_pdf_lines(pdf_path: Path) -> list[Line]:
    from pypdf import PdfReader

    reader = PdfReader(str(pdf_path))
    lines: list[Line] = []
    for i, page in enumerate(reader.pages):
        if i == 0:
            continue  # cover sheet
        lines.extend(page_lines(page.extract_text() or "", i + 1))
    return lines


def build_chunks(doc: dict, lines: list[Line]) -> tuple[list[dict], dict]:
    body_start = find_body_start(lines)
    toc = parse_toc(lines, body_start)
    sections = split_sections(lines[body_start:])

    base = {
        k: doc[k]
        for k in ("doc_id", "short_name", "program", "degree", "doc_type", "language",
                  "role", "source_tier", "valid_from", "valid_to", "bekanntmachung")
    }
    base["audience"] = "student"  # permission label; staff-only docs come later

    chunks: list[dict] = []
    for sec in sections:
        if sec.kind == "table":
            # Raw per-page text for now; proper table parsing is a later step.
            for page in sorted({ln.page for ln in sec.lines if ln.text}):
                text = "\n".join(ln.text for ln in sec.lines if ln.page == page and ln.text)
                chunks.append(_chunk(base, sec, None, text, page, page, kind="table"))
            continue

        title, entfaellt = clean_title(sec.title)
        sec.title = title
        blocks = split_absaetze(sec.lines) or [(None, [])]
        for abs_no, blines in blocks:
            text = join_lines([ln.raw for ln in blines])
            if entfaellt and not text:
                # Keep repealed § retrievable so the system can say "this rule
                # was removed" instead of finding nothing (refusal test cases).
                text = f"§ {sec.number} {title} [entfällt]"
            pages = [ln.page for ln in blines if ln.text] or [sec.lines[0].page if sec.lines else 0]
            c = _chunk(base, sec, abs_no, text, min(pages), max(pages), kind=sec.kind)
            c["entfaellt"] = entfaellt
            chunks.append(c)

    main_paras = {s.number: s.title for s in sections if s.kind == "paragraph" and s.anlage is None}
    report = {
        "doc_id": doc["doc_id"],
        "paragraphs": len(main_paras),
        "chunks": len(chunks),
        "toc_numbers_missing_in_body": sorted(set(toc) - set(main_paras)),
        "toc_title_differs": {
            n: {"toc": clean_title(toc[n])[0], "body": main_paras[n]}
            for n in sorted(set(toc) & set(main_paras))
            if _norm(clean_title(toc[n])[0]) != _norm(main_paras[n])
        },
        "entfaellt": sorted(c["paragraph"] for c in chunks if c.get("entfaellt")),
        "max_chars": max(len(c["text"]) for c in chunks),
    }
    return chunks, report


def _norm(s: str) -> str:
    return re.sub(r"\W+", "", s).lower()


def _chunk(base: dict, sec: Section, abs_no: int | None, text: str,
           page_start: int, page_end: int, kind: str) -> dict:
    prefix = ""
    if sec.anlage and kind != "table":
        m = ANLAGE_RE.match(sec.anlage)
        prefix = f"Anl{m.group(1) or ''}:" if m else "Anl:"
    if kind == "paragraph":
        para = f"{prefix}§{sec.number}"
        cite = (f"Anlage {ANLAGE_RE.match(sec.anlage).group(1) or ''} ".replace("  ", " ")
                if sec.anlage else "") + f"§ {sec.number}"
        if abs_no is not None:
            cite += f" Abs. {abs_no}"
    elif kind == "preamble":
        para, cite = "Präambel", "Präambel"
    else:  # table
        para, cite = "Anlage", sec.anlage or "Anlage"
    chunk_id = f"{base['doc_id']}:{para}" + (f":Abs{abs_no}" if abs_no is not None else "")
    if kind == "table":
        chunk_id += f":p{page_start}"
    return {
        "chunk_id": chunk_id,
        **base,
        "kind": kind,
        "part": sec.part,
        "anlage": sec.anlage,
        "paragraph": para,
        "paragraph_title": sec.title if kind == "paragraph" else None,
        "absatz": abs_no,
        "citation": f"{cite} {base['short_name']}",
        "page_start": page_start,
        "page_end": page_end,
        "text": text,
    }


def main() -> int:
    docs = json.loads(MANIFEST.read_text(encoding="utf-8"))["documents"]
    pos = [d for d in docs if d["doc_type"] == "pruefungsordnung"]
    OUT.parent.mkdir(parents=True, exist_ok=True)

    all_chunks = []
    for doc in pos:
        pdf = RAW_DIR / f"{doc['doc_id']}.pdf"
        if not pdf.exists():
            print(f"missing {pdf} — run scripts/download_sources.py first", file=sys.stderr)
            return 1
        chunks, report = build_chunks(doc, read_pdf_lines(pdf))
        all_chunks.extend(chunks)
        print(json.dumps(report, ensure_ascii=False))

    with OUT.open("w", encoding="utf-8") as f:
        for c in all_chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(f"\n{len(all_chunks)} chunks from {len(pos)} documents -> {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
