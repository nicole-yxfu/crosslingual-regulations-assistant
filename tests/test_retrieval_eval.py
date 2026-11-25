"""Tests for version selection, BM25, and the Recall / McNemar arithmetic.

BGE-M3 is not tested here (2 GB model); scripts/check_bge_m3.py covers it.
"""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import evaluate as E  # noqa: E402
import retrieval as R  # noqa: E402
import versions as V  # noqa: E402

TODAY = date(2026, 11, 16)


class ApplicablePO(unittest.TestCase):
    def doc(self, *args, as_of=TODAY):
        return V.get_applicable_po(*args, as_of=as_of).doc_id

    def test_no_enrollment_date_means_the_po_in_force(self):
        self.assertEqual(self.doc(None), V.PO_2024)
        self.assertEqual(self.doc(None, as_of=date(2023, 5, 1)), V.PO_2017)

    def test_enrolled_from_winter_2024_gets_new_po(self):
        self.assertEqual(self.doc("2024-10"), V.PO_2024)
        self.assertEqual(self.doc("2025-10-15"), V.PO_2024)

    def test_enrolled_earlier_keeps_old_po_unless_switched(self):
        self.assertEqual(self.doc("2023-10", False), V.PO_2017)
        self.assertEqual(self.doc("2023-10", None), V.PO_2017)
        self.assertEqual(self.doc("2022-10", True), V.PO_2024)

    def test_old_po_ends_after_march_2028(self):
        self.assertEqual(self.doc("2023-10", False, as_of=date(2028, 3, 31)), V.PO_2017)
        self.assertEqual(self.doc("2023-10", False, as_of=date(2028, 4, 1)), V.PO_2024)

    def test_reason_cites_section_30(self):
        self.assertIn("§ 30", V.get_applicable_po("2023-10", False, as_of=TODAY).citation)


class VersionFilter(unittest.TestCase):
    def c(self, doc, paragraph):
        return {"doc_id": doc, "paragraph": paragraph}

    def test_drops_the_other_cl_version_only(self):
        self.assertFalse(V.chunk_allowed(self.c(V.PO_2017, "§5"), V.PO_2024))
        self.assertTrue(V.chunk_allowed(self.c(V.PO_2024, "§5"), V.PO_2024))
        self.assertTrue(V.chunk_allowed(self.c("po_bsc_cl_2025", "§5"), V.PO_2024))
        self.assertTrue(V.chunk_allowed(self.c("guide_how_to_master_cl_2020", "4.3"), V.PO_2017))

    def test_transition_rules_stay_for_old_po_students(self):
        self.assertTrue(V.chunk_allowed(self.c(V.PO_2024, "§30"), V.PO_2017))
        self.assertFalse(V.chunk_allowed(self.c(V.PO_2024, "§5"), V.PO_2017))


class BM25Ranking(unittest.TestCase):
    CHUNKS = [
        {"chunk_id": "a", "paragraph_title": "Wiederholung", "text": "Prüfungen können einmal wiederholt werden."},
        {"chunk_id": "b", "paragraph_title": "Regelstudienzeit", "text": "Die Regelstudienzeit beträgt vier Semester."},
        {"chunk_id": "c", "paragraph_title": None, "text": "Die Masterarbeit umfasst 30 ECTS-Credits."},
    ]

    def setUp(self):
        self.bm25 = R.BM25(self.CHUNKS)

    def test_matching_chunk_ranks_first(self):
        self.assertEqual(self.bm25.search("Regelstudienzeit Semester", k=1)[0][0], "b")
        self.assertEqual(self.bm25.search("30 ECTS", k=1)[0][0], "c")

    def test_no_shared_tokens_scores_zero(self):
        self.assertTrue(all(s == 0 for _, s in self.bm25.search("挂科了能补考几次", k=3)))

    def test_allowed_restricts_the_ranking(self):
        top = self.bm25.search("Regelstudienzeit", k=3, allowed={"a", "c"})
        self.assertEqual({cid for cid, _ in top}, {"a", "c"})


class RecallAndMcNemar(unittest.TestCase):
    def test_any_and_all(self):
        self.assertTrue(E.is_hit(["x", "g1"], ["g1", "g2"], "any"))
        self.assertFalse(E.is_hit(["x", "g1"], ["g1", "g2"], "all"))
        self.assertTrue(E.is_hit(["g2", "g1"], ["g1", "g2"], "all"))

    def test_mcnemar_exact(self):
        self.assertEqual(E.mcnemar_exact(0, 0), 1.0)
        self.assertAlmostEqual(E.mcnemar_exact(0, 6), 2 / 64)
        self.assertEqual(E.mcnemar_exact(3, 3), 1.0)

    def test_refusals_are_not_scored(self):
        class Fixed:
            def search(self, query, k, allowed=None):
                return [("g", 1.0)]
        qs = [{"qid": "q1", "lang": "zh", "source": "synthetic", "type": "single", "text": "?",
               "enrollment_date": None, "switched_to_new_po": None, "gold_chunk_ids": ["g"], "gold_match": "any"},
              {"qid": "q2", "lang": "zh", "source": "synthetic", "type": "refusal", "text": "?",
               "enrollment_date": None, "switched_to_new_po": None, "gold_chunk_ids": [], "gold_match": "any"}]
        rows = E.run(qs, Fixed(), [], k=5, version_filter=False, as_of=TODAY)
        self.assertEqual([(r["qid"], r["hit"]) for r in rows], [("q1", True)])


class PrivateQuestions(unittest.TestCase):
    """WhatsApp questions stay in data/local/ and never reach results/."""

    def q(self, qid, source):
        return {"qid": qid, "lang": "en", "text": f"question {qid}", "type": "single",
                "enrollment_date": None, "switched_to_new_po": None, "gold_chunk_ids": ["g"],
                "gold_match": "any", "source": source}

    def test_results_keep_no_private_text(self):
        class Fixed:
            def search(self, query, k, allowed=None):
                return [("g", 1.0)]
        rows = E.run([self.q("q1", "synthetic"), self.q("q2", "whatsapp_group")], Fixed(), [],
                     k=5, version_filter=False, as_of=TODAY)
        self.assertEqual([r["query"] for r in rows], ["question q1", None])

    def test_private_question_in_public_file_is_an_error(self):
        import json
        import tempfile

        import eval_questions as Q
        public_dir = Path(tempfile.mkdtemp())          # outside data/local
        local_dir = Q.LOCAL / "tmp_unittest"
        local_dir.mkdir(parents=True, exist_ok=True)
        try:
            pub, loc = public_dir / "pub.jsonl", local_dir / "priv.jsonl"
            pub.write_text(json.dumps(self.q("q1", "whatsapp_group")) + "\n", encoding="utf-8")
            loc.write_text(json.dumps(self.q("q1", "whatsapp_group")) + "\n", encoding="utf-8")
            _, problems = Q.validate_files([pub, loc], {"g"})
            self.assertTrue(any("public file" in p for p in problems))
            self.assertTrue(any("appears in both" in p for p in problems))
            _, problems = Q.validate_files([loc], {"g"})
            self.assertEqual(problems, [])
        finally:
            for f in (public_dir / "pub.jsonl", local_dir / "priv.jsonl"):
                f.unlink(missing_ok=True)
            local_dir.rmdir()
            public_dir.rmdir()


class DevSplit(unittest.TestCase):
    QS = [{"qid": q} for q in ("q1", "q2", "q3")]

    def test_test_split_leaves_out_dev_questions(self):
        self.assertEqual([q["qid"] for q in E.select_split(self.QS, "test", {"q2"})], ["q1", "q3"])
        self.assertEqual([q["qid"] for q in E.select_split(self.QS, "dev", {"q2"})], ["q2"])
        self.assertEqual(len(E.select_split(self.QS, "all", {"q2"})), 3)

    def test_draw_is_stratified_and_repeatable(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
        import make_dev_split as D
        qs = [{"qid": f"a{i}", "type": "single", "source": "synthetic"} for i in range(20)] + \
             [{"qid": f"b{i}", "type": "refusal", "source": "synthetic"} for i in range(5)]
        first, second = D.draw(qs, seed=1, size=5), D.draw(qs, seed=1, size=5)
        self.assertEqual(first, second)
        self.assertEqual((sum(q.startswith("a") for q in first), sum(q.startswith("b") for q in first)), (4, 1))


class GroupedDevSplit(unittest.TestCase):
    def test_dev_and_test_share_no_gold_chunk(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
        import make_dev_split as D
        qs = [{"qid": "a1", "type": "single", "gold_chunk_ids": ["x"]},
              {"qid": "a2", "type": "single", "gold_chunk_ids": ["x", "y"]},
              {"qid": "a3", "type": "single", "gold_chunk_ids": ["y"]},
              {"qid": "b1", "type": "single", "gold_chunk_ids": ["z"]},
              {"qid": "r1", "type": "refusal", "gold_chunk_ids": []}]
        self.assertIn(["a1", "a2", "a3"], D.clusters(qs))
        for seed in range(20):
            dev = set(D.draw_grouped(qs, seed=seed, size=3))
            dev_gold = {g for q in qs if q["qid"] in dev for g in q["gold_chunk_ids"]}
            test_gold = {g for q in qs if q["qid"] not in dev for g in q["gold_chunk_ids"]}
            self.assertFalse(dev_gold & test_gold)


class GoldSetMacro(unittest.TestCase):
    def test_repeated_gold_counts_once(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
        import run_baselines as RB
        rows = [{"gold": ["a"], "hit": True}] * 9 + [{"gold": ["b"], "hit": False}]
        self.assertEqual(RB.gold_set_macro(rows), "0.500")


if __name__ == "__main__":
    unittest.main()
