"""Tests for the review-sheet merge (scripts/review_sheet.py)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import review_sheet as RS  # noqa: E402

TODAY = "2026-11-17"


def row(qid, lang, text, notes):
    return {"qid": qid, "lang": lang, "text": text, "type": "single", "enrollment_date": None,
            "switched_to_new_po": None, "gold_chunk_ids": ["a:§1"], "gold_match": "any",
            "source": "synthetic", "expected_answer": "A", "notes": notes}


ROWS = [
    row("q1", "zh", "问题一", "draft by Claude, not yet reviewed"),
    row("q1", "en", "Question one", "en version drafted by Claude from the zh original, not yet reviewed"),
    row("q1", "de", "Frage eins", "de version drafted by Claude from the zh original, not yet reviewed"),
    row("q2", "zh", "问题二", "draft by Claude, not yet reviewed"),
    row("q2", "en", "Question two", "en version drafted by Claude from the zh original, not yet reviewed"),
    row("q2", "de", "Frage zwei", "de version drafted by Claude from the zh original, not yet reviewed"),
]


def sheet_row(qid, status, **kw):
    base = {"qid": qid, "status": status, "zh": "", "en": "", "de": "",
            "gold_chunk_ids": "a:§1", "gold_match": "any", "expected_answer": "A", "comment": ""}
    base.update(kw)
    return base


class ApplyReview(unittest.TestCase):
    def test_empty_status_leaves_question_untouched(self):
        out, rep = RS.apply_review(ROWS, [sheet_row("q1", "", de="Geändert")], TODAY)
        self.assertEqual(out, ROWS)
        self.assertEqual(rep["edited"], [])

    def test_ok_removes_draft_mark_in_all_languages(self):
        out, _ = RS.apply_review(ROWS, [sheet_row("q1", "ok")], TODAY)
        q1 = [r for r in out if r["qid"] == "q1"]
        self.assertTrue(all(RS.DRAFT_MARK not in r["notes"] for r in q1))
        self.assertTrue(all(f"reviewed {TODAY}" in r["notes"] for r in q1))
        self.assertTrue(all(RS.DRAFT_MARK in r["notes"] for r in out if r["qid"] == "q2"))

    def test_edits_go_to_the_right_language_and_gold_to_all(self):
        out, rep = RS.apply_review(ROWS, [sheet_row("q1", "changed", de="Neue Frage",
                                                    gold_chunk_ids="a:§1\na:§2")], TODAY)
        q1 = {r["lang"]: r for r in out if r["qid"] == "q1"}
        self.assertEqual(q1["de"]["text"], "Neue Frage")
        self.assertEqual(q1["zh"]["text"], "问题一")
        self.assertTrue(all(r["gold_chunk_ids"] == ["a:§1", "a:§2"] for r in q1.values()))
        self.assertIn("q1/de: text, gold_chunk_ids", rep["edited"])

    def test_drop_removes_all_languages(self):
        out, rep = RS.apply_review(ROWS, [sheet_row("q2", "drop")], TODAY)
        self.assertEqual({r["qid"] for r in out}, {"q1"})
        self.assertEqual(rep["drop"], ["q2"])

    def test_comment_kept_once_on_the_original(self):
        out, rep = RS.apply_review(ROWS, [sheet_row("q1", "ok", comment="gold unsicher")], TODAY)
        with_comment = [r["lang"] for r in out if "reviewer: gold unsicher" in r["notes"]]
        self.assertEqual(with_comment, ["zh"])
        self.assertEqual(rep["comments"], ["q1: gold unsicher"])

    def test_unknown_status_and_qid_are_errors(self):
        _, rep = RS.apply_review(ROWS, [sheet_row("q1", "maybe"), sheet_row("q9", "ok")], TODAY)
        self.assertEqual(len(rep["errors"]), 2)


class Export(unittest.TestCase):
    def test_one_sheet_row_per_question_with_gold_text(self):
        corpus = {"a:§1": {"citation": "§ 1 PO", "text": "Text des Absatzes."}}
        sheet = RS.to_sheet_rows(ROWS, corpus)
        self.assertEqual([s["qid"] for s in sheet], ["q1", "q2"])
        self.assertEqual((sheet[0]["zh"], sheet[0]["de"]), ("问题一", "Frage eins"))
        self.assertIn("[§ 1 PO]", sheet[0]["gold_text"])
        self.assertEqual(sheet[0]["status"], "")


class ReImport(unittest.TestCase):
    def test_importing_the_same_row_twice_keeps_one_comment(self):
        once, _ = RS.apply_review(ROWS, [sheet_row("q1", "ok", comment="gold unsicher")], TODAY)
        twice, _ = RS.apply_review(once, [sheet_row("q1", "ok", comment="gold unsicher")], "2026-11-25")
        zh = [r for r in twice if r["qid"] == "q1" and r["lang"] == "zh"][0]
        self.assertEqual(zh["notes"].count("reviewer: gold unsicher"), 1)
        self.assertIn(f"reviewed {TODAY}", zh["notes"])


if __name__ == "__main__":
    unittest.main()
