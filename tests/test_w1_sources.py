"""Tests for the guide / exam-office parsers, the question validator and the glossary.

Run:  python -m unittest discover -s tests -v
"""

import csv
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import eval_questions as EQ  # noqa: E402
import parse_extra as X  # noqa: E402

GUIDE_PDF = ROOT / "data" / "local" / "guide_how_to_master_cl_2020.pdf"
EXAM_PAGE = ROOT / "data" / "raw" / "procedure_exam_organization_en.html"
EN_PO = ROOT / "data" / "raw" / "po_msc_cl_2017_en.pdf"


class LatexText(unittest.TestCase):
    def test_umlauts_and_ligatures(self):
        self.assertEqual(X.fix_latex_text("Antrag auf Genehmigung des R¨ucktritts"),
                         "Antrag auf Genehmigung des Rücktritts")
        self.assertEqual(X.fix_latex_text("ﬁnd the Pr¨ufungsamt"), "find the Prüfungsamt")


class GuideSections(unittest.TestCase):
    PAGES = [
        "Contents\n1 Frequently Asked Questions 4\n1.1 Exams . . . 4\n2 Study plan 8\n"
        "2.1 Duration 8\n2.2 Credit points 8\n1",
        "1 Frequently Asked Questions\n1.1 Exams\nYou may repeat once.\n2 Study plan\n2.1 Duration\n"
        "Four semesters.\n2.2 Credit points\n3 CP = 90 minutes lecture\n6 CP = 120 minutes\n4",
    ]

    def test_headings_only_in_toc_order(self):
        secs = X.split_guide(self.PAGES)
        self.assertEqual([s["number"] for s in secs], ["1", "1.1", "2", "2.1", "2.2"])
        cp = " ".join(secs[-1]["lines"])
        self.assertIn("3 CP = 90 minutes lecture", cp)  # not mistaken for section 3
        self.assertNotIn("4", [ln.strip() for ln in secs[-1]["lines"]])  # page number dropped


class ExamOfficePanels(unittest.TestCase):
    HTML = (
        '<div class="panel panel-default "><h3 class="panel-title"><a href="#">First</a></h3>'
        '<div class="panel-body"><div><ul><li>One <strong>bold</strong></li></ul></div></div></div></div>'
        '<div class="panel panel-default "><h3 class="panel-title"><a href="#">Second</a></h3>'
        '<div class="panel-body"><div><p>Two&nbsp;words</p></div><p>Permalink:</p></div></div>'
        '<script>var x;</script><div class="segment">footer links</div>'
    )

    def test_panels_split_and_tail_cut(self):
        doc = {"doc_id": "p", "short_name": "Page", "url": "u", "retrieved": "2026-11-15"}
        chunks = X.procedure_chunks(doc, self.HTML)
        self.assertEqual([c["paragraph_title"] for c in chunks], ["First", "Second"])
        self.assertEqual(chunks[0]["text"], "• One bold")
        self.assertEqual(chunks[1]["text"], "Two words")
        self.assertNotIn("footer", chunks[1]["text"])


@unittest.skipUnless(EXAM_PAGE.exists(), "run scripts/download_sources.py first")
class RealExamOfficePage(unittest.TestCase):
    def test_withdrawal_panel(self):
        docs = {d["doc_id"]: d for d in json.loads(X.MANIFEST.read_text())["documents"]}
        chunks = X.procedure_chunks(docs["procedure_exam_organization_en"], EXAM_PAGE.read_text("utf-8"))
        self.assertGreaterEqual(len(chunks), 6)
        w = next(c for c in chunks if c["paragraph_title"].startswith("Withdrawal"))
        self.assertIn("seven days before the exam", w["text"])
        self.assertIn("withdraw/p", w["text"])
        self.assertEqual(w["source_tier"], "procedure")


@unittest.skipUnless(GUIDE_PDF.exists(), "local_only guide not present")
class RealGuide(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from pypdf import PdfReader
        docs = {d["doc_id"]: d for d in json.loads(X.MANIFEST.read_text())["documents"]}
        pages = [p.extract_text() or "" for p in PdfReader(str(GUIDE_PDF)).pages]
        cls.chunks = {c["paragraph"]: c for c in X.guide_chunks(docs["guide_how_to_master_cl_2020"], pages)}

    def test_known_sections(self):
        self.assertIn("Two failed modules can be dropped", self.chunks["4.3"]["text"])
        self.assertIn("Rücktritts", self.chunks["4.2"]["text"])  # umlaut repaired
        self.assertEqual(self.chunks["3.2.2"]["paragraph_title"], "Elective Modules: 60 CP total")
        self.assertEqual(self.chunks["4.2"]["source_tier"], "guide")

    def test_personal_data_chapters_skipped(self):
        self.assertFalse([k for k in self.chunks if k.split(".")[0] in {"13", "14", "15"}])


class GoldOverlap(unittest.TestCase):
    CHUNKS = {"a:§1": {"text": "Ein noch nicht bestandenes Wahlmodul kann gewechselt werden."}}

    def q(self, lang, text, gold=("a:§1",)):
        return {"qid": "q1", "lang": lang, "text": text, "gold_chunk_ids": list(gold)}

    def test_copied_statute_terms_are_flagged(self):
        shared, ratio = EQ.gold_overlap(self.q("de", "Kann ich ein Wahlmodul wechseln?"), self.CHUNKS)
        self.assertEqual(shared, {"wahlmodul"})
        self.assertGreater(ratio, 0)

    def test_colloquial_paraphrase_has_no_overlap(self):
        shared, ratio = EQ.gold_overlap(self.q("de", "Kann ich ein Wahlfach tauschen?"), self.CHUNKS)
        self.assertEqual((shared, ratio), (set(), 0.0))

    def test_not_defined_for_chinese_or_refusals(self):
        self.assertIsNone(EQ.gold_overlap(self.q("zh", "能换选修吗？"), self.CHUNKS))
        self.assertIsNone(EQ.gold_overlap(self.q("de", "Wie hoch ist die Miete?", gold=()), self.CHUNKS))


class QuestionValidator(unittest.TestCase):
    IDS = {"a:§1", "a:§2", "b:§1"}

    def q(self, **kw):
        base = {"qid": "q1", "lang": "zh", "text": "问题", "type": "single", "enrollment_date": None,
                "switched_to_new_po": None, "gold_chunk_ids": ["a:§1"], "gold_match": "any",
                "source": "whatsapp_group"}
        base.update(kw)
        return base

    def test_valid(self):
        self.assertEqual(EQ.validate_question(self.q(), self.IDS), [])

    def test_rules(self):
        cases = {
            "unknown gold": self.q(gold_chunk_ids=["zzz"]),
            "refusal with gold": self.q(type="refusal"),
            "multi_step with any": self.q(type="multi_step", gold_chunk_ids=["a:§1", "a:§2"]),
            "multi_step one gold": self.q(type="multi_step", gold_match="all"),
            "version without date": self.q(type="version"),
            "bad date": self.q(enrollment_date="2023/10"),
            "bad lang": self.q(lang="fr"),
            "bad source": self.q(source="chatgpt"),
        }
        for name, q in cases.items():
            self.assertTrue(EQ.validate_question(q, self.IDS), name)

    def test_language_versions_must_agree(self):
        import tempfile
        rows = [self.q(), self.q(lang="de", text="Frage", gold_chunk_ids=["a:§2"])]
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8") as f:
            f.write("\n".join(json.dumps(r, ensure_ascii=False) for r in rows))
        _, problems = EQ.validate_file(Path(f.name), self.IDS)
        self.assertTrue(any("disagree on 'gold_chunk_ids'" in p for p in problems))


@unittest.skipUnless((ROOT / "data" / "processed" / "po_chunks.jsonl").exists(), "parse the corpus first")
class ExamplesFile(unittest.TestCase):
    def test_examples_are_valid(self):
        chunk_ids = set(EQ.load_corpus())
        _, problems = EQ.validate_file(ROOT / "data" / "eval" / "examples.jsonl", chunk_ids)
        if not (ROOT / "data" / "processed" / "guide_chunks.jsonl").exists():
            self.skipTest("guide not parsed")
        self.assertEqual(problems, [])


class Glossary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (ROOT / "data" / "glossary.csv").open(encoding="utf-8") as f:
            cls.rows = list(csv.DictReader(f))

    def test_shape(self):
        ids = [r["id"] for r in self.rows]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreaterEqual(len(self.rows), 50)
        self.assertTrue(all(r["de"] and r["zh"] for r in self.rows))

    @unittest.skipUnless(EN_PO.exists(), "run scripts/download_sources.py first")
    def test_official_english_is_really_in_the_translation(self):
        from pypdf import PdfReader
        text = " ".join((p.extract_text() or "") for p in PdfReader(str(EN_PO)).pages)
        text = " ".join(text.split()).lower().replace("’", "'")
        missing = [r["en_official"] for r in self.rows
                   if r["en_official"] and r["en_official"].lower() not in text]
        self.assertEqual(missing, [])


class LocalOnlyGold(unittest.TestCase):
    def q(self, gold):
        return {"qid": "q1", "lang": "zh", "text": "?", "type": "single", "enrollment_date": None,
                "switched_to_new_po": None, "gold_chunk_ids": gold, "gold_match": "any", "source": "synthetic"}

    def test_gold_in_an_unparsed_local_only_doc_is_not_an_error(self):
        doc = next(iter(EQ.LOCAL_ONLY_DOCS))
        self.assertEqual(EQ.validate_question(self.q([f"{doc}:1.3.1"]), {"po:§1"}), [])

    def test_once_parsed_its_ids_are_checked(self):
        doc = next(iter(EQ.LOCAL_ONLY_DOCS))
        errs = EQ.validate_question(self.q([f"{doc}:9.9"]), {f"{doc}:1.3.1"})
        self.assertTrue(any("unknown gold" in e for e in errs))


class SupportChunks(unittest.TestCase):
    def q(self, **kw):
        base = {"qid": "q1", "lang": "zh", "text": "?", "type": "single", "enrollment_date": None,
                "switched_to_new_po": None, "gold_chunk_ids": ["a:§1"], "gold_match": "any", "source": "synthetic"}
        base.update(kw)
        return base

    def test_support_ids_are_checked_and_kept_apart_from_gold(self):
        ids = {"a:§1", "a:§2"}
        self.assertEqual(EQ.validate_question(self.q(support_chunk_ids=["a:§2"]), ids), [])
        unknown = EQ.validate_question(self.q(support_chunk_ids=["a:§9"]), ids)
        repeated = EQ.validate_question(self.q(support_chunk_ids=["a:§1"]), ids)
        self.assertTrue(any("unknown support" in e for e in unknown))
        self.assertTrue(any("repeat gold" in e for e in repeated))


if __name__ == "__main__":
    unittest.main()
