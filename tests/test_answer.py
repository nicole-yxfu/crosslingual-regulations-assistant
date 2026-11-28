"""Tests for cited answers (src/answer.py) and their metrics (src/eval_answer.py).

No API calls: a fake LLM returns fixed JSON.
"""

import json
import sys
import tempfile
import unittest
from collections import Counter as Counter_
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import answer as A  # noqa: E402
import eval_answer as EA  # noqa: E402

CORPUS = {
    "po_msc_cl_2024:§19:Abs2": {"chunk_id": "po_msc_cl_2024:§19:Abs2", "citation": "§ 19 Abs. 2 PO M.Sc. CL 2024",
                                "source_tier": "regulation", "paragraph_title": "Wiederholung",
                                "text": "Nicht bestandene Prüfungsleistungen können\nzweimal wiederholt werden."},
    "po_msc_cl_2024:§17:Abs1": {"chunk_id": "po_msc_cl_2024:§17:Abs1", "citation": "§ 17 Abs. 1 PO M.Sc. CL 2024",
                                "source_tier": "regulation", "paragraph_title": None,
                                "text": "Ein Rücktritt ist bis sieben Tage vor der Prüfung möglich."},
    "po_msc_cl_2017:§5:Abs3": {"chunk_id": "po_msc_cl_2017:§5:Abs3", "citation": "§ 5 Abs. 3 PO M.Sc. CL 2017",
                               "source_tier": "regulation", "paragraph_title": None, "text": "Höchstens 12 ECTS."},
    "po_msc_cl_2024:§25": {"chunk_id": "po_msc_cl_2024:§25", "citation": "§ 25 PO M.Sc. CL 2024",
                           "source_tier": "regulation", "paragraph_title": None, "text": "Freiversuch."},
}


def q(qid="q1", lang="en", type_="single", gold=("po_msc_cl_2024:§19:Abs2",), match="any", **kw):
    return {"qid": qid, "lang": lang, "text": f"question {qid}", "type": type_, "enrollment_date": None,
            "switched_to_new_po": None, "gold_chunk_ids": list(gold), "gold_match": match,
            "source": "synthetic", **kw}


class FakeLLM:
    deployment = "fake"

    def __init__(self, reply):
        self.reply, self.calls = reply, 0
        self.usage = type("U", (), {"prompt_tokens": 0, "completion_tokens": 0})()

    def chat(self, system, user, effort="low", schema=None):
        self.calls += 1
        self.usage.prompt_tokens += 100
        self.usage.completion_tokens += 20
        return json.dumps(self.reply)


class Prompt(unittest.TestCase):
    def test_version_comes_from_the_rules_not_the_model(self):
        self.assertIn("PO M.Sc. CL 2017", A.student_facts(q(enrollment_date="2023-10")))
        self.assertIn("PO M.Sc. CL 2024", A.student_facts(q(enrollment_date="2023-10", switched_to_new_po=True)))
        self.assertIn("PO M.Sc. CL 2024", A.student_facts(q()))

    def test_open_book_lists_passages_and_asks_for_the_question_language(self):
        system, user = A.build_prompt(q(lang="zh"), [CORPUS["po_msc_cl_2024:§19:Abs2"]])
        self.assertIn("Chinese", system)
        self.assertIn("[1] § 19 Abs. 2 PO M.Sc. CL 2024 Wiederholung (binding regulation)", user)
        self.assertIn("können zweimal", user)            # whitespace normalised

    def test_schema_restricts_passage_numbers(self):
        s = A.schema(False, 5)
        self.assertEqual(s["properties"]["citations"]["items"]["properties"]["passage"]["enum"], [1, 2, 3, 4, 5])
        self.assertIn("citation", A.schema(True, 0)["properties"]["citations"]["items"]["properties"])


class Answering(unittest.TestCase):
    def test_answers_are_cached_and_private_ones_stay_local(self):
        pub, loc = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        reply = {"answerable": True, "answer": "Twice.", "missing": "",
                 "citations": [{"passage": 1, "quote": "zweimal wiederholt"}]}
        qs = [q("q1"), q("q2", source="whatsapp_group")]
        retrieved = {("q1", "en"): ["po_msc_cl_2024:§19:Abs2"], ("q2", "en"): ["po_msc_cl_2024:§19:Abs2"]}
        with mock.patch.object(A, "ANSWERS", pub), mock.patch.object(A, "LOCAL_ANSWERS", loc):
            llm = FakeLLM(reply)
            rows, new = A.answer_all(qs, CORPUS, retrieved, llm, closed_book=False)
            self.assertEqual((new, llm.calls), (2, 2))
            rows, new = A.answer_all(qs, CORPUS, retrieved, llm, closed_book=False)
            self.assertEqual((new, llm.calls), (0, 2))
            self.assertEqual(len((pub / "fake_open.jsonl").read_text().splitlines()), 1)
            self.assertIn('"q2"', (loc / "fake_open.jsonl").read_text())
            self.assertNotIn('"q2"', (pub / "fake_open.jsonl").read_text())


class Metrics(unittest.TestCase):
    def row(self, citations, answerable=True, mode="open", answer="You can retake it twice.", retrieved=None):
        return {"mode": mode, "retrieved": retrieved or ["po_msc_cl_2024:§17:Abs1", "po_msc_cl_2024:§19:Abs2"],
                "output": {"answerable": answerable, "answer": answer, "citations": citations, "missing": ""},
                "prompt_tokens": 100, "completion_tokens": 20, "latency_s": 1.0}

    def test_open_book_citation_maps_to_the_retrieved_chunk(self):
        s = EA.score(self.row([{"passage": 2, "quote": "können zweimal wiederholt werden"}]), q(), CORPUS)
        self.assertTrue(s["gold_cited"])
        self.assertEqual(s["precision"], 1.0)
        self.assertEqual(s["quote_ok"], [True])

    def test_wrong_passage_and_invented_quote(self):
        s = EA.score(self.row([{"passage": 1, "quote": "dreimal wiederholt"}]), q(), CORPUS)
        self.assertFalse(s["gold_cited"])
        self.assertEqual((s["precision"], s["quote_ok"]), (0.0, [False]))

    def test_support_counts_for_precision_not_for_gold(self):
        s = EA.score(self.row([{"passage": 1, "quote": "bis sieben Tage"}]),
                     q(support_chunk_ids=["po_msc_cl_2024:§17:Abs1"]), CORPUS)
        self.assertEqual((s["precision"], s["gold_cited"]), (1.0, False))

    def test_multi_step_needs_every_gold_chunk(self):
        two = q(type_="multi_step", gold=("po_msc_cl_2024:§19:Abs2", "po_msc_cl_2024:§17:Abs1"), match="all")
        one = EA.score(self.row([{"passage": 2, "quote": "zweimal"}]), two, CORPUS)
        both = EA.score(self.row([{"passage": 2, "quote": "zweimal"}, {"passage": 1, "quote": "Rücktritt"}]),
                        two, CORPUS)
        self.assertEqual((one["gold_cited"], both["gold_cited"]), (False, True))

    def test_closed_book_citations_are_parsed_and_checked(self):
        cites = [{"citation": "§ 19 Abs. 2 PO M.Sc. CL 2024", "quote": "zweimal wiederholt"},
                 {"citation": "§ 19 Abs. 9 PO M.Sc. CL 2024", "quote": ""},       # no such Absatz
                 {"citation": "§ 25", "quote": ""}]                                # no Abs., applicable PO
        s = EA.score(self.row(cites, mode="closed", retrieved=[None]), q(), CORPUS)
        self.assertEqual(s["fabricated"], 1)
        self.assertTrue(s["gold_cited"])

    def test_parse_citation_uses_the_named_po(self):
        self.assertEqual(EA.parse_citation("§ 5 Abs. 3 PO 2017", "po_msc_cl_2024", CORPUS),
                         ("po_msc_cl_2017:§5:Abs3", True))
        self.assertEqual(EA.parse_citation("no paragraph here", "po_msc_cl_2024", CORPUS), (None, False))

    def test_agent_citations_must_exist_and_have_been_returned(self):
        row = {"mode": "agent", "retrieved": ["po_msc_cl_2024:§19:Abs2"],
               "output": {"answerable": True, "answer": "Twice.", "missing": "", "citations": [
                   {"chunk_id": "po_msc_cl_2024:§19:Abs2", "quote": "zweimal wiederholt"},
                   {"chunk_id": "po_msc_cl_2024:§17:Abs1", "quote": "Rücktritt"},     # exists, never returned
                   {"chunk_id": "po_msc_cl_2024:§99", "quote": "x"}]},               # does not exist
               "prompt_tokens": 1, "completion_tokens": 1, "latency_s": 1.0, "n_tool_calls": 2, "hit_limit": False}
        s = EA.score(row, q(), CORPUS)
        self.assertEqual((s["fabricated"], s["cited_unseen"], s["gold_cited"]), (1, 1, True))
        self.assertEqual(s["quote_ok"], [True, True, False])

    def test_refusal_and_language(self):
        s = EA.score(self.row([], answerable=False, answer="Die Unterlagen regeln das nicht."),
                     q(type_="refusal", gold=(), lang="de"), CORPUS)
        self.assertTrue(s["refused"])
        self.assertTrue(s["lang_ok"])
        self.assertEqual(EA.detect_lang("补考可以考两次，依据是第十九条第二款。"), "zh")

    def test_rates_split_v1_and_addendum_refusals(self):
        rows = [EA.score(self.row([], answerable=False, answer="This is not covered by the regulations."),
                         q(qid, type_="refusal", gold=()), CORPUS, frozenset({"q9"})) for qid in ("q1", "q9")]
        m = EA.metric_rows(rows)
        self.assertTrue(m["refusal accuracy (v1, out-of-domain)"].startswith("1.000 (1/1)"))
        self.assertTrue(m["refusal accuracy (v1.1, hard in-domain)"].startswith("1.000 (1/1)"))


class Judge(unittest.TestCase):
    def test_kappa(self):
        import judge as J
        self.assertEqual(J.kappa(["yes", "no"], ["yes", "no"]), 1.0)
        self.assertAlmostEqual(J.kappa(["yes", "yes", "no", "no"], ["yes", "no", "yes", "no"]), 0.0)

    def test_sample_is_fixed_and_balanced_per_language(self):
        import judge as J
        pairs = [(q(f"q{i}", lang, t), {"output": {"answerable": i % 5 != 0}})
                 for i in range(40) for lang in ("zh", "en", "de") for t in ("single", "version")]
        first, second = J.sample(pairs), J.sample(pairs)
        self.assertEqual([(a["qid"], a["lang"]) for a, _ in first], [(a["qid"], a["lang"]) for a, _ in second])
        self.assertEqual(Counter_(a["lang"] for a, _ in first), {"zh": 20})
        self.assertTrue(all(r["output"]["answerable"] for _, r in first))


class ContentFilter(unittest.TestCase):
    """Azure refuses some real questions (e.g. mentioning illness): no crash, a recorded fallback."""

    class Filtering(FakeLLM):
        def chat(self, system, user, effort="low", schema=None):
            import llm as L
            raise L.ContentFiltered("content_filter")

    def test_answer_is_recorded_as_blocked(self):
        pub, loc = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        with mock.patch.object(A, "ANSWERS", pub), mock.patch.object(A, "LOCAL_ANSWERS", loc):
            rows, new = A.answer_all([q("q1")], CORPUS, {("q1", "en"): ["po_msc_cl_2024:§19:Abs2"]},
                                     self.Filtering({}), closed_book=False)
        self.assertTrue(rows[0]["content_filtered"])
        self.assertFalse(rows[0]["output"]["answerable"])

    def test_translation_falls_back_to_the_question(self):
        import translate as T
        out, new = T.translate_questions([q("q1")], "plain", self.Filtering({}), {}, [])
        self.assertEqual(out[("q1", "en")], "question q1")
        self.assertTrue(new[0]["content_filtered"])


if __name__ == "__main__":
    unittest.main()
