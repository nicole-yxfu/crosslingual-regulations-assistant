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

    def test_filter_table_needs_the_same_pairs(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
        import run_baselines as RB
        a = {("bm25", "original"): [{"qid": "q1", "lang": "zh", "hit": False},
                                     {"qid": "q2", "lang": "zh", "hit": True}]}
        b = {("bm25", "original"): [{"qid": "q1", "lang": "zh", "hit": True}]}
        self.assertIsNone(RB.filter_table(a, b))        # public clone vs committed files with private rows
        self.assertIn("| bm25+original open |", RB.filter_table(b, b))


class ErrorAnalysis(unittest.TestCase):
    ROLES = {"po_msc_cl_2024": "CL PO, other Absatz", "po_bsc_cl_2025": "distractor PO",
             "guide_how_to_master_cl_2020": "guide"}

    def cause(self, gold, top):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
        import error_analysis as EA
        return EA.miss_cause({"gold": gold, "top": top}, self.ROLES)

    def test_causes_first_match_wins(self):
        g = ["po_msc_cl_2024:§17:Abs1", "po_msc_cl_2024:§17:Abs2"]
        self.assertEqual(self.cause(g, ["po_msc_cl_2024:§17:Abs1", "po_bsc_cl_2025:§17:Abs2"]), "partial")
        self.assertEqual(self.cause(g, ["guide_how_to_master_cl_2020:4.3", "po_bsc_cl_2025:§17:Abs2"]),
                         "wrong program")
        self.assertEqual(self.cause(g, ["guide_how_to_master_cl_2020:4.3", "po_msc_cl_2024:§5:Abs1"]),
                         "guide / FAQ")
        self.assertEqual(self.cause(g, ["po_msc_cl_2024:§5:Abs1"]), "other")


class ProgramFilter(unittest.TestCase):
    CHUNKS = [{"chunk_id": cid, "doc_id": cid.split(":")[0], "paragraph": cid.split(":")[1]} for cid in (
        "po_msc_cl_2024:§5", "po_msc_cl_2017:§5", "po_bsc_cl_2025:§5", "po_msc_inf_se_2022:§5",
        "guide_how_to_master_cl_2020:4.3", "procedure_exam_organization_en:withdrawal")]
    Q = {"enrollment_date": None, "switched_to_new_po": None}

    def test_removes_other_programs_keeps_shared_documents(self):
        allowed = E.allowed_ids(self.Q, self.CHUNKS, TODAY, program="msc_cl")
        self.assertEqual(allowed, {"po_msc_cl_2024:§5", "guide_how_to_master_cl_2020:4.3",
                                   "procedure_exam_organization_en:withdrawal"})

    def test_open_corpus_keeps_distractors(self):
        allowed = E.allowed_ids(self.Q, self.CHUNKS, TODAY)
        self.assertIn("po_bsc_cl_2025:§5", allowed)
        self.assertNotIn("po_msc_cl_2017:§5", allowed)          # version filter still on
        self.assertIsNone(E.allowed_ids(self.Q, self.CHUNKS, TODAY, version_filter=False))

    def test_every_document_has_a_program(self):
        programs = E.doc_programs()
        for doc in {c["doc_id"] for c in self.CHUNKS}:
            self.assertIn(doc, programs)


class RerankerCache(unittest.TestCase):
    """Score cache and NaN guard, with a fake cross-encoder (the real one is 2 GB)."""

    def make(self, cache_path, outputs):
        import numpy as np

        class FakeModel:
            calls = []

            def predict(self, pairs, **kw):
                self.calls.append(len(pairs))
                return [outputs(q, t) for q, t in pairs]

        r = object.__new__(R.Reranker)
        r.np, r.model, r.cache_path, r.cache = np, FakeModel(), cache_path, {}
        r.text = {"a": "alpha", "b": "beta"}
        r.first, r.depth = type("F", (), {"search": lambda self, q, k, allowed=None: [("a", 0), ("b", 0)]})(), 20
        return r

    def test_reranks_and_reuses_cached_scores(self):
        import tempfile
        path = Path(tempfile.mkdtemp()) / "scores.jsonl"
        r = self.make(path, lambda q, t: 1.0 if t == "beta" else 0.0)
        self.assertEqual([c for c, _ in r.search("q", k=2)], ["b", "a"])
        r.search("q", k=2)
        self.assertEqual(r.model.calls, [2])                  # second search: all from cache
        fresh = self.make(path, lambda q, t: float("nan"))    # reloads the cache from disk
        fresh.cache = {}
        import json
        fresh.cache = {row["key"]: row["score"] for row in map(json.loads, path.open())}
        self.assertEqual([c for c, _ in fresh.search("q", k=2)], ["b", "a"])
        path.unlink()

    def test_score_query_replaces_the_question_for_scoring_only(self):
        seen = []
        r = self.make(None, lambda q, t: (seen.append(q), 1.0 if t == "alpha" else 0.0)[1])
        top = r.search("frage auf englisch", k=2, original="question as asked", score_query="deutsche Übersetzung")
        self.assertEqual([c for c, _ in top], ["a", "b"])
        self.assertEqual(set(seen), {"deutsche Übersetzung"})

    def test_non_finite_scores_fail_loudly(self):
        r = self.make(None, lambda q, t: float("nan"))
        with self.assertRaises(RuntimeError):
            r.search("q", k=2)


class TierCap(unittest.TestCase):
    def reg(self, c):
        return c.startswith("po")

    def test_caps_lower_tiers_and_keeps_order(self):
        ranking = ["g1", "g2", "po1", "f1", "po2", "po3", "g3", "po4", "po5", "po6", "po7", "po8"]
        out = R.tier_cap(ranking, self.reg)
        self.assertEqual(out[:5], ["g1", "po1", "po2", "po3", "po4"])        # 1 lower-tier in top 5
        self.assertEqual(sum(not self.reg(c) for c in out[:10]), 2)          # 2 in top 10
        self.assertEqual([c for c in out if not self.reg(c)], ["g1", "g2", "f1", "g3"])
        self.assertEqual(sorted(out), sorted(ranking))

    def test_fills_with_lower_tiers_when_regulation_runs_out(self):
        self.assertEqual(R.tier_cap(["g1", "g2", "po1", "g3"], self.reg), ["g1", "po1", "g2", "g3"])

    def test_regulation_only_ranking_is_unchanged(self):
        self.assertEqual(R.tier_cap(["po3", "po1", "po2"], self.reg), ["po3", "po1", "po2"])


if __name__ == "__main__":
    unittest.main()
