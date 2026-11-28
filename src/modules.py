"""The module table of the M.Sc. CL examination regulations (Anlage), as data.

    python src/modules.py build          # data/modules.csv -> data/processed/modules.sqlite
    python src/modules.py 2017            # all modules of PO 2017, with totals per category
    python src/modules.py 2024 deep       # modules whose name contains "deep"

data/modules.csv is copied by hand from the Anlage "Übersicht über die Modulprüfungen"
of both PO versions (PDF page and printed page in every row), because the PDF text
loses the semester columns. Elective modules are one row per PO: the Anlage lists
only the allowed forms ("variants": achievement + exam + ECTS) and the 51 / 60 ECTS
total; which course belongs to which catalogue is in the module handbook, not here.

get_modules() is the agent's tool: parameterised SQL, the LLM never writes SQL.
Abbreviations (Anlage, Erläuterungen): P compulsory, W elective; USL ungraded and BSL
graded coursework; V exam prerequisite; PL module exam; LBP course-accompanying exam.
"""

from __future__ import annotations

import csv
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSV = ROOT / "data" / "modules.csv"
DB = ROOT / "data" / "processed" / "modules.sqlite"
VERSIONS = ("2017", "2024")
DOC = {"2017": "PO M.Sc. CL 2017", "2024": "PO M.Sc. CL 2024"}
ANLAGE_CHUNK = {"2017": "po_msc_cl_2017:Anlage:p20", "2024": "po_msc_cl_2024:Anlage:p21"}


def build(db: Path = DB, csv_path: Path = CSV) -> Path:
    db.parent.mkdir(parents=True, exist_ok=True)
    if db.exists():
        db.unlink()
    con = sqlite3.connect(db)
    con.execute("""CREATE TABLE modules (po_version TEXT, nr INTEGER, module TEXT, category TEXT,
                   required TEXT, semesters TEXT, study_achievement TEXT, exam TEXT, ects INTEGER,
                   variants TEXT, pdf_page INTEGER, printed_page INTEGER)""")
    with csv_path.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    con.executemany("INSERT INTO modules VALUES (:po_version, :nr, :module, :category, :required, :semesters, "
                    ":study_achievement, :exam, :ects, :variants, :pdf_page, :printed_page)", rows)
    con.commit()
    con.close()
    return db


def connect(db: Path = DB) -> sqlite3.Connection:
    if not db.exists() or db.stat().st_mtime < CSV.stat().st_mtime:
        build(db)
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    return con


def get_modules(po_version: str, module: str | None = None, category: str | None = None) -> dict:
    """Modules of one PO version (optionally filtered by a name fragment or category),
    plus ECTS totals per category. Every value comes from a parameterised query."""
    po_version = str(po_version).strip()
    if po_version not in VERSIONS:
        return {"error": f"po_version must be one of {list(VERSIONS)}"}
    con = connect()
    sql, params = "SELECT * FROM modules WHERE po_version = ?", [po_version]
    if module:
        sql += " AND lower(module) LIKE ?"
        params.append(f"%{module.lower()}%")
    if category:
        sql += " AND category = ?"
        params.append(category)
    rows = [dict(r) for r in con.execute(sql + " ORDER BY nr", params)]
    totals = {r["category"]: r["total"] for r in con.execute(
        "SELECT category, SUM(ects) AS total FROM modules WHERE po_version = ? GROUP BY category", [po_version])}
    con.close()
    for r in rows:
        r["semesters"] = [int(s) for s in r["semesters"].split(";")] if r["semesters"] else []
    return {"po_version": po_version, "source": f"Anlage {DOC[po_version]} (PDF page {rows[0]['pdf_page']})"
            if rows else f"Anlage {DOC[po_version]}", "citation_chunk": ANLAGE_CHUNK[po_version],
            "modules": rows, "ects_totals": totals, "ects_total_program": sum(totals.values())}


def main(argv: list[str]) -> int:
    if argv[:1] == ["build"]:
        print(f"-> {build().relative_to(ROOT)}")
        return 0
    if not argv:
        print(__doc__)
        return 2
    import json
    print(json.dumps(get_modules(argv[0], argv[1] if len(argv) > 1 else None), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
