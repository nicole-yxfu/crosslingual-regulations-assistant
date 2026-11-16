"""Parse the two non-PO sources into the same chunk format as src/parse_po.py.

* procedure_exam_organization_en (HTML, official, non-binding): the exam office's
  "Exam organization" page. It is an accordion of panels — one chunk per panel.
* guide_how_to_master_cl_2020 (PDF, unofficial, local_only): the student
  representatives' guide. One chunk per numbered section that has its own text.
  Headings are accepted only in table-of-contents order, which keeps body lines
  such as "3 CP = 90 minutes lecture" from being read as section "3".
  Chapters 13 (contact persons), 14 (link lists) and 15 (course table with
  lecturer names) are skipped: personal data, no regulatory content.

Output (gitignored, rebuilt from the sources):
    data/processed/procedure_chunks.jsonl
    data/processed/guide_chunks.jsonl

Usage:
    python src/parse_extra.py
"""

from __future__ import annotations

import html
import json
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from parse_po import MANIFEST, RAW_DIR, ROOT, join_lines  # noqa: E402

OUT_DIR = ROOT / "data" / "processed"
BASE_KEYS = ("doc_id", "short_name", "program", "degree", "doc_type", "language",
             "role", "source_tier", "valid_from", "valid_to", "bekanntmachung")
GUIDE_SKIP_CHAPTERS = {"13", "14", "15"}

SECTION_RE = re.compile(r"^(\d+(?:\.\d+)*)\s+(\S.*)$")
TOC_LEADER_RE = re.compile(r"(?:\s*\.){2,}\s*\d+\s*$|\s+\d+\s*$")
# LaTeX PDFs put the diaeresis before the letter as a separate glyph: "R¨ucktritt"
DIAERESIS_RE = re.compile(r"¨\s?([AOUaou])")
UMLAUT = {"a": "ä", "o": "ö", "u": "ü", "A": "Ä", "O": "Ö", "U": "Ü"}


def base_fields(doc: dict) -> dict:
    out = {k: doc.get(k) for k in BASE_KEYS}
    out["audience"] = "student"
    return out


def empty_structure() -> dict:
    """PO-specific fields, kept so every corpus file has the same columns."""
    return {"part": None, "anlage": None, "absatz": None, "entfaellt": False}


# ------------------------------------------------------------------ guide


def fix_latex_text(s: str) -> str:
    s = DIAERESIS_RE.sub(lambda m: UMLAUT[m.group(1)], s)
    return unicodedata.normalize("NFKC", s)  # "ﬁ" -> "fi"


def guide_toc(pages: list[str], first_body_page: int) -> list[str]:
    """Section numbers in table-of-contents order (pages before the body)."""
    numbers: list[str] = []
    for text in pages[:first_body_page]:
        for line in text.split("\n"):
            m = SECTION_RE.match(line.strip())
            if m and m.group(1) not in numbers:
                numbers.append(m.group(1))
    return numbers


def first_body_page(pages: list[str]) -> int:
    """The body starts on the first page whose first line is chapter 1's heading."""
    for i, text in enumerate(pages):
        lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
        if lines and SECTION_RE.match(lines[0]) and SECTION_RE.match(lines[0]).group(1) == "1" \
                and not any("Contents" in ln for ln in lines[:3]):
            return i
    raise ValueError("could not find the start of chapter 1")


def split_guide(pages: list[str]) -> list[dict]:
    """Return sections: {number, title, page_start, page_end, lines}."""
    start = first_body_page(pages)
    order = guide_toc(pages, start)
    pos = 0  # index of the next expected section number in `order`
    sections: list[dict] = []
    current: dict | None = None
    for page_no, text in enumerate(pages[start:], start=start + 1):
        for raw in text.split("\n"):
            s = raw.strip()
            if not s:
                continue
            if s.isdigit() and current is not None:
                continue  # page number at the foot of the page
            m = SECTION_RE.match(s)
            if m and pos < len(order) and m.group(1) == order[pos]:
                current = {"number": m.group(1), "title": m.group(2).strip(),
                           "page_start": page_no, "page_end": page_no, "lines": []}
                sections.append(current)
                pos += 1
                continue
            if current is not None:
                current["lines"].append(raw)
                current["page_end"] = page_no
    missing = order[pos:]
    if missing:
        raise ValueError(f"TOC sections never found in the body: {missing[:5]}")
    return sections


def guide_chunks(doc: dict, pages: list[str]) -> list[dict]:
    pages = [fix_latex_text(p) for p in pages]
    chunks = []
    for sec in split_guide(pages):
        if sec["number"].split(".")[0] in GUIDE_SKIP_CHAPTERS:
            continue
        text = join_lines(sec["lines"])
        if not text:
            continue  # pure container heading such as "1.3 ... regarding Examinations"
        chunks.append({
            "chunk_id": f"{doc['doc_id']}:{sec['number']}",
            **base_fields(doc),
            "kind": "section",
            **empty_structure(),
            "paragraph": sec["number"],
            "paragraph_title": sec["title"],
            "citation": f"Abschnitt {sec['number']} {doc['short_name']}",
            "page_start": sec["page_start"],
            "page_end": sec["page_end"],
            "text": text,
        })
    return chunks


# ------------------------------------------------------------- web page

PANEL_START = '<div class="panel panel-default'
PANEL_TITLE_RE = re.compile(r'<h3 class="panel-title">\s*<a[^>]*>(.*?)</a>', re.S)
# Markup that follows the last panel of an accordion; the last panel's text ends there.
PANEL_TAIL_MARKERS = ('<div class="flexblocks', "<footer", 'class="pgelement', "<script",
                      '<div class="segment')


def iter_panels(page_html: str):
    """Yield (title_html, body_html) for each accordion panel, in page order.

    Split on panel boundaries instead of matching closing </div>s: the number of
    nested divs inside a panel body varies from panel to panel.
    """
    starts = [m.start() for m in re.finditer(re.escape(PANEL_START), page_html)]
    for i, s in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else len(page_html)
        piece = page_html[s:end]
        tails = [piece.find(t, 1) for t in PANEL_TAIL_MARKERS if piece.find(t, 1) > 0]
        if tails:
            piece = piece[: min(tails)]
        title = PANEL_TITLE_RE.search(piece)
        body_at = piece.find('class="panel-body"')
        if title and body_at > 0:
            yield title.group(1), piece[piece.index(">", body_at) + 1 :]


def html_to_text(fragment: str) -> str:
    s = re.sub(r"<br\s*/?>", "\n", fragment)
    s = re.sub(r"<li[^>]*>", "\n• ", s)
    s = re.sub(r"</(p|li|ul|ol|div|h\d)>", "\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s).replace("\xa0", " ")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in s.split("\n")]
    return "\n".join(ln for ln in lines if ln)


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48]


def procedure_chunks(doc: dict, page_html: str) -> list[dict]:
    chunks = []
    for i, (title_html, body_html) in enumerate(iter_panels(page_html), start=1):
        title = html_to_text(title_html).replace("\n", " ")
        text = re.sub(r"\n?Permalink:\s*$", "", html_to_text(body_html))
        if not text:
            continue
        chunks.append({
            "chunk_id": f"{doc['doc_id']}:{slug(title)}",
            **base_fields(doc),
            "kind": "web_section",
            **empty_structure(),
            "paragraph": f"panel{i}",
            "paragraph_title": title,
            "citation": f"„{title}“ — {doc['short_name']} ({doc['url']}, abgerufen {doc['retrieved']})",
            "page_start": None,
            "page_end": None,
            "text": text,
        })
    return chunks


# ------------------------------------------------------------------ main


def main() -> int:
    from pypdf import PdfReader

    docs = {d["doc_id"]: d for d in json.loads(MANIFEST.read_text(encoding="utf-8"))["documents"]}
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    proc = docs["procedure_exam_organization_en"]
    page = (RAW_DIR / f"{proc['doc_id']}.html").read_text(encoding="utf-8")
    pchunks = procedure_chunks(proc, page)

    guide = docs["guide_how_to_master_cl_2020"]
    gpath = ROOT / guide["local_file"]
    if not gpath.exists():
        print(f"missing {gpath} (local_only source) — guide skipped", file=sys.stderr)
        gchunks = []
    else:
        gchunks = guide_chunks(guide, [p.extract_text() or "" for p in PdfReader(str(gpath)).pages])

    for name, chunks in (("procedure_chunks.jsonl", pchunks), ("guide_chunks.jsonl", gchunks)):
        with (OUT_DIR / name).open("w", encoding="utf-8") as f:
            for c in chunks:
                f.write(json.dumps(c, ensure_ascii=False) + "\n")
        print(f"{len(chunks):3d} chunks -> data/processed/{name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
