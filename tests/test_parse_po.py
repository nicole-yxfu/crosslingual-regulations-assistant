"""Tests for src/parse_po.py.

Unit tests use small synthetic inputs; the integration tests run on the real
PDFs and are skipped when data/raw/ has not been downloaded.

Run:  python -m unittest discover -s tests -v
"""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import parse_po as P  # noqa: E402


def L(*texts, page=2):
    return [P.Line(t, page) for t in texts]


class JoinLines(unittest.TestCase):
    def test_soft_hyphen_is_joined(self):
        self.assertEqual(P.join_lines(["dem Prüfungsaus-", "schuss vorlegen"]),
                         "dem Prüfungsausschuss vorlegen")

    def test_coordination_hyphen_is_kept(self):
        self.assertEqual(P.join_lines(["Studien- ", "und Prüfungsleistungen"]),
                         "Studien- und Prüfungsleistungen")
        self.assertEqual(P.join_lines(["Studien-", "und Prüfungsleistungen"]),
                         "Studien- und Prüfungsleistungen")

    def test_capitalised_continuation_is_compound(self):
        # "ECTS-" + "Credits": a real compound hyphen, next word capitalised
        self.assertEqual(P.join_lines(["60 ECTS-", "Credits"]), "60 ECTS-Credits")
        # trailing space before the line break = the hyphen was not a line-break split
        self.assertEqual(P.join_lines(["Bachelor- ", "Abschluss"]), "Bachelor- Abschluss")

    def test_wrapped_date_is_not_a_list_item(self):
        self.assertEqual(P.join_lines(["die Ordnung vom", "25. Juli 2019 tritt außer Kraft."]),
                         "die Ordnung vom 25. Juli 2019 tritt außer Kraft.")

    def test_list_items_stay_on_own_line(self):
        out = P.join_lines(["Die Masterprüfung besteht aus", "1. den Modulen,", "2. der Masterarbeit."])
        self.assertEqual(out, "Die Masterprüfung besteht aus\n1. den Modulen,\n2. der Masterarbeit.")


class PageLines(unittest.TestCase):
    def test_leading_page_number_dropped(self):
        lines = P.page_lines(" \n \n13 \n \n(3) Text", 14)
        self.assertNotIn("13", [ln.text for ln in lines])
        self.assertEqual(lines[0].page, 14)

    def test_number_inside_text_kept(self):
        lines = P.page_lines("(1) Text\n30\n", 5)
        self.assertIn("30", [ln.text for ln in lines])


class Titles(unittest.TestCase):
    def test_entfaellt_marker(self):
        self.assertEqual(P.clean_title("Freischussregelung [entfällt] "), ("Freischussregelung", True))
        self.assertEqual(P.clean_title("Freischussregelung (entfällt)"), ("Freischussregelung", True))
        self.assertEqual(P.clean_title("Masterarbeit"), ("Masterarbeit", False))


class Sections(unittest.TestCase):
    def test_sequential_headings_and_in_text_references(self):
        lines = L(
            "Präambel", "Diese Ordnung regelt ...",
            "I. Allgemeines",
            "§ 1 Zweck der Prüfung", "Text eins.",
            "§ 10 Abs. 5 entsprechend.",       # in-text reference, wrong number anyway
            "§ 2 Abs. 3 gilt entsprechend.",   # right number, but not a heading
            "§ 2 Mastergrad", "Text zwei.",
            "II. Masterprüfung",
            "§ 3 Masterarbeit", "Text drei.",
        )
        secs = P.split_sections(lines)
        self.assertEqual([s.kind for s in secs], ["preamble", "paragraph", "paragraph", "paragraph"])
        self.assertEqual([s.number for s in secs[1:]], [1, 2, 3])
        self.assertEqual(secs[1].part, "I. Allgemeines")
        self.assertEqual(secs[3].part, "II. Masterprüfung")
        body1 = " ".join(ln.text for ln in secs[1].lines)
        self.assertIn("§ 10 Abs. 5 entsprechend.", body1)
        self.assertIn("§ 2 Abs. 3 gilt entsprechend.", body1)

    def test_signature_is_cut(self):
        secs = P.split_sections(L("Präambel", "x", "§ 1 Inkrafttreten", "(1) Gilt ab heute.",
                                  "Stuttgart, den 18. Juli 2024", "Rektor"))
        self.assertNotIn("Rektor", " ".join(ln.text for ln in secs[1].lines))

    def test_anlage_with_wrapped_title_and_own_numbering(self):
        secs = P.split_sections(L(
            "Präambel", "x",
            "§ 1 Zweck", "Text.",
            "Anlage 2: Fachspezifische Bestimmungen für den Masterstudiengang",
            "Software Engineering",
            "§ 1 Die Masterprüfung", "(1) Text.",
        ))
        self.assertEqual([s.kind for s in secs], ["preamble", "paragraph", "paragraph"])
        self.assertEqual(secs[2].number, 1)
        self.assertEqual(secs[2].anlage,
                         "Anlage 2: Fachspezifische Bestimmungen für den Masterstudiengang Software Engineering")

    def test_absaetze_are_sequential(self):
        blocks = P.split_absaetze(L("(1) Erstens, siehe", "(3) nicht hier.", "(2) Zweitens."))
        self.assertEqual([n for n, _ in blocks], [1, 2])
        self.assertIn("(3) nicht hier.", " ".join(ln.text for ln in blocks[0][1]))

    def test_no_absaetze_gives_single_block(self):
        self.assertEqual([n for n, _ in P.split_absaetze(L("Nur ein Satz."))], [None])


@unittest.skipUnless((P.RAW_DIR / "po_msc_cl_2024.pdf").exists(), "run scripts/download_sources.py first")
class RealDocuments(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        docs = {d["doc_id"]: d for d in json.loads(P.MANIFEST.read_text())["documents"]}
        cls.results = {}
        for doc_id in ("po_msc_cl_2024", "po_msc_cl_2017", "po_bsc_cl_2025", "po_msc_inf_se_2022"):
            cls.results[doc_id] = P.build_chunks(docs[doc_id], P.read_pdf_lines(P.RAW_DIR / f"{doc_id}.pdf"))

    def chunk(self, doc_id, chunk_id):
        return next(c for c in self.results[doc_id][0] if c["chunk_id"] == f"{doc_id}:{chunk_id}")

    def test_every_toc_paragraph_found(self):
        for doc_id, (_, report) in self.results.items():
            self.assertEqual(report["toc_numbers_missing_in_body"], [], doc_id)
        self.assertEqual(self.results["po_msc_cl_2024"][1]["paragraphs"], 30)
        self.assertEqual(self.results["po_bsc_cl_2025"][1]["paragraphs"], 33)

    def test_body_title_wins_over_stale_toc(self):
        # The 2024 TOC still says "§ 23 Praktikum [entfällt]"; the body has a new § 23.
        c = self.chunk("po_msc_cl_2024", "§23:Abs1")
        self.assertEqual(c["paragraph_title"], "Optional Research Project CL")
        self.assertFalse(c["entfaellt"])
        self.assertIn(23, self.results["po_msc_cl_2024"][1]["toc_title_differs"])

    def test_known_absatz_content(self):
        c = self.chunk("po_msc_cl_2024", "§19:Abs2")
        self.assertIn("einmal wiederholt", c["text"])
        self.assertEqual(c["citation"], "§ 19 Abs. 2 PO M.Sc. CL 2024")

    def test_version_difference_is_visible(self):
        self.assertIn("60 ECTS-Credits", self.chunk("po_msc_cl_2017", "§5:Abs3")["text"])
        self.assertIn("51 ECTS-Credits", self.chunk("po_msc_cl_2024", "§5:Abs3")["text"])

    def test_entfaellt_paragraph_is_retrievable_text(self):
        c = self.chunk("po_msc_cl_2024", "§25")
        self.assertTrue(c["entfaellt"])
        self.assertIn("Freischussregelung", c["text"])

    def test_signature_not_in_last_paragraph(self):
        self.assertNotIn("Rektor", self.chunk("po_msc_cl_2024", "§30:Abs3")["text"])

    def test_chunk_ids_unique_and_texts_nonempty(self):
        for doc_id, (chunks, _) in self.results.items():
            ids = [c["chunk_id"] for c in chunks]
            self.assertEqual(len(ids), len(set(ids)), doc_id)
            self.assertTrue(all(c["text"].strip() for c in chunks), doc_id)


if __name__ == "__main__":
    unittest.main()
