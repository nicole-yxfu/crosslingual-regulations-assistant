"""Which version of the M.Sc. CL examination regulations applies to a student.

Rule-based on purpose (plan rule 1): the LLM never decides this. The rules are
PO 2024 § 30:

  Abs. 1  PO 2024 is in force from 2024-10-01; PO 2017 ends at the same time.
  Abs. 2  PO 2024 applies to students enrolled from winter semester 2024/25.
          Students enrolled earlier could switch by written, irrevocable
          application, due by 2024-10-31.
  Abs. 3  Students who started earlier may finish under PO 2017, but at most
          until 2028-03-31.

Usage:
    python src/versions.py 2023-10            # -> po_msc_cl_2017 + reason
    python src/versions.py 2022-10 --switched
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import date

PO_2017 = "po_msc_cl_2017"
PO_2024 = "po_msc_cl_2024"
CL_PO_VERSIONS = (PO_2017, PO_2024)

PO_2024_IN_FORCE = date(2024, 10, 1)
PO_2017_IN_FORCE = date(2017, 10, 1)
PO_2017_LAST_DAY = date(2028, 3, 31)
TRANSITION_SECTION = "§30"  # PO 2024 § 30 governs students of both versions


@dataclass(frozen=True)
class Applicable:
    doc_id: str
    reason: str
    citation: str


def parse_date(s: str) -> date:
    """'YYYY-MM' (first of the month) or 'YYYY-MM-DD'."""
    parts = [int(p) for p in s.split("-")]
    return date(parts[0], parts[1], parts[2] if len(parts) > 2 else 1)


def get_applicable_po(enrollment_date: str | date | None,
                      switched_to_new_po: bool | None = None,
                      as_of: date | None = None) -> Applicable:
    as_of = as_of or date.today()
    if enrollment_date is None:
        doc = PO_2024 if as_of >= PO_2024_IN_FORCE else PO_2017
        return Applicable(doc, "no enrollment date given: the PO in force on that day applies",
                          "§ 30 Abs. 1 PO M.Sc. CL 2024")
    enrolled = parse_date(enrollment_date) if isinstance(enrollment_date, str) else enrollment_date

    if enrolled >= PO_2024_IN_FORCE:
        return Applicable(PO_2024, "enrolled from winter semester 2024/25",
                          "§ 30 Abs. 2 Satz 1 PO M.Sc. CL 2024")
    if switched_to_new_po:
        return Applicable(PO_2024, "enrolled earlier, switched to PO 2024 by application",
                          "§ 30 Abs. 2 Satz 2-3 PO M.Sc. CL 2024")
    if as_of > PO_2017_LAST_DAY:
        return Applicable(PO_2024, "PO 2017 could only be used until 2028-03-31",
                          "§ 30 Abs. 3 PO M.Sc. CL 2024")
    reason = "enrolled before winter semester 2024/25, did not switch"
    if enrolled < PO_2017_IN_FORCE:
        reason += " (enrolled before PO 2017; the earlier PO is not in the corpus)"
    return Applicable(PO_2017, reason, "§ 30 Abs. 3 PO M.Sc. CL 2024")


def chunk_allowed(chunk: dict, applicable_doc: str) -> bool:
    """Version filter: drop the CL PO version that does not apply.

    Other documents (distractor POs, exam-office page, guide) always stay: the
    retriever has to cope with them. PO 2024 § 30 always stays, because the
    transition rules are what makes PO 2017 apply in the first place.
    """
    doc = chunk["doc_id"]
    if doc not in CL_PO_VERSIONS or doc == applicable_doc:
        return True
    return doc == PO_2024 and chunk.get("paragraph", "").replace(" ", "") == TRANSITION_SECTION


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    a = get_applicable_po(argv[0], "--switched" in argv)
    print(f"{a.doc_id}\n  {a.reason}\n  {a.citation}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
