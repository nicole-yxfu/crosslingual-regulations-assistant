"""Tests for glossary matching, the translation cache, RRF and the LLM cost log.

No API calls: the LLM is replaced by a fake that records what it was asked.
"""

import sys
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import evaluate as E  # noqa: E402
import llm as L  # noqa: E402
import retrieval as R  # noqa: E402
import translate as T  # noqa: E402

GLOSSARY = [
    {"de": "Wahlmodul", "en_official": "elective", "en_student": "elective module",
     "zh": "选修模块", "zh_student": "选修课"},
    {"de": "Modul", "en_official": "module", "en_student": "", "zh": "模块", "zh_student": "课"},
    {"de": "Prüfungsordnung (PO)", "en_official": "exam regulations", "en_student": "",
     "zh": "考试条例", "zh_student": "考试规章"},
]


class FakeLLM:
    deployment = "fake"

    def __init__(self):
        self.calls = []

    def chat(self, system, user, effort="low"):
        self.calls.append((system, user))
        return f"DE<{user[-6:]}>"


class GlossaryMatching(unittest.TestCase):
    def test_chinese_student_word_maps_to_statute_term(self):
        terms = T.match_terms("有一门选修课挂了，能换吗？", "zh", GLOSSARY)
        self.assertIn(("选修课", "Wahlmodul"), terms)

    def test_single_character_phrases_are_ignored(self):
        self.assertEqual(T.match_terms("这门课难吗？", "zh", GLOSSARY), [])

    def test_english_matches_whole_words_only(self):
        self.assertIn(("elective", "Wahlmodul"), T.match_terms("Can I swap an Elective?", "en", GLOSSARY))
        self.assertEqual(T.match_terms("electives-free semester", "en", GLOSSARY), [])

    def test_parenthesis_dropped_from_german_term(self):
        self.assertIn(("考试条例", "Prüfungsordnung"), T.match_terms("考试条例在哪里？", "zh", GLOSSARY))

    def test_plain_variant_sends_question_only(self):
        system, user, terms = T.build_prompt("选修课能换吗？", "zh", "plain", GLOSSARY)
        self.assertEqual((system, user, terms), (T.SYSTEM_PLAIN, "选修课能换吗？", []))

    def test_glossary_variant_lists_matched_terms(self):
        system, user, _ = T.build_prompt("选修课能换吗？", "zh", "glossary", GLOSSARY)
        self.assertEqual(system, T.SYSTEM_GLOSSARY)
        self.assertIn("选修课 → Wahlmodul", user)


class TranslationCache(unittest.TestCase):
    QS = [{"qid": "q1", "lang": "zh", "text": "选修课能换吗？"},
          {"qid": "q1", "lang": "de", "text": "Kann ich ein Wahlfach tauschen?"}]

    def test_german_passes_through_and_cache_prevents_second_call(self):
        llm, cache = FakeLLM(), {}
        out, new = T.translate_questions(self.QS, "plain", llm, cache, GLOSSARY)
        self.assertEqual(out[("q1", "de")], "Kann ich ein Wahlfach tauschen?")
        self.assertEqual((len(llm.calls), len(new)), (1, 1))
        T.translate_questions(self.QS, "plain", llm, cache, GLOSSARY)
        self.assertEqual(len(llm.calls), 1)

    def test_edited_question_is_translated_again(self):
        llm, cache = FakeLLM(), {}
        T.translate_questions(self.QS, "plain", llm, cache, GLOSSARY)
        edited = [{"qid": "q1", "lang": "zh", "text": "挂了的选修课能换吗？"}]
        T.translate_questions(edited, "plain", llm, cache, GLOSSARY)
        self.assertEqual(len(llm.calls), 2)


    def test_glossary_change_triggers_retranslation(self):
        llm, cache = FakeLLM(), {}
        q = [{"qid": "q1", "lang": "zh", "text": "选修课能换吗？"}]
        T.translate_questions(q, "glossary", llm, cache, GLOSSARY)
        changed = [dict(GLOSSARY[0], de="Wahlpflichtmodul")] + GLOSSARY[1:]
        T.translate_questions(q, "glossary", llm, cache, changed)
        self.assertEqual(len(llm.calls), 2)
        T.translate_questions(q, "plain", llm, {}, changed)   # plain ignores the glossary
        T.translate_questions(q, "plain", llm, {}, GLOSSARY)
        self.assertEqual(len(llm.calls), 4)  # separate empty caches: one call each

    def test_load_translations_reads_the_private_cache_too(self):
        """WhatsApp translations live in data/local/translations; loading must find them."""
        import json
        import tempfile
        from unittest import mock
        pub, loc = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        qs = [{"qid": "q1", "lang": "zh", "text": "选修课能换吗？"},
              {"qid": "q2", "lang": "en", "text": "Can I swap an elective?"}]
        with mock.patch.object(T, "CACHE_DIR", pub), mock.patch.object(T, "LOCAL_CACHE_DIR", loc), \
                mock.patch.object(T, "load_glossary", return_value=GLOSSARY):
            _, new = T.translate_questions(qs, "plain", FakeLLM(), {}, GLOSSARY)
            for row, private in zip(new, (False, True)):
                T.cache_path("fake", "plain", private).write_text(json.dumps(row) + "\n", encoding="utf-8")
            out = T.load_translations("fake", "plain", qs)
        self.assertEqual(set(out), {("q1", "zh"), ("q2", "en")})


class RRF(unittest.TestCase):
    def test_document_ranked_well_in_both_lists_wins(self):
        fused = R.rrf([["a", "b", "c"], ["b", "c", "a"]])
        self.assertEqual(fused[0][0], "b")
        self.assertAlmostEqual(fused[0][1], 1 / 62 + 1 / 61)

    def test_document_in_one_list_only_still_counts(self):
        ids = [cid for cid, _ in R.rrf([["a"], ["z"]])]
        self.assertEqual(set(ids), {"a", "z"})

    def test_fused_uses_translated_query_for_bm25_and_original_for_dense(self):
        seen = {}

        class Spy:
            def __init__(self, name):
                self.name = name

            def search(self, query, k=5, allowed=None):
                seen[self.name] = query
                return [("x", 1.0)]

        q = {"qid": "q1", "lang": "zh", "source": "synthetic", "type": "single", "text": "选修课能换吗？",
             "enrollment_date": None, "switched_to_new_po": None, "gold_chunk_ids": ["x"], "gold_match": "any"}
        rows = E.run([q], E.Fused(Spy("bm25"), Spy("dense")), [], k=5, version_filter=False,
                     as_of=date(2026, 11, 19), queries={("q1", "zh"): "Kann ich das Wahlmodul wechseln?"})
        self.assertEqual(seen, {"bm25": "Kann ich das Wahlmodul wechseln?", "dense": "选修课能换吗？"})
        self.assertTrue(rows[0]["hit"])


class CostLog(unittest.TestCase):
    def test_reasoning_tokens_are_counted_and_billed_as_output(self):
        u = L.Usage(price_in=1.0, price_out=10.0)
        u.add(SimpleNamespace(prompt_tokens=1000, completion_tokens=500,
                              completion_tokens_details=SimpleNamespace(reasoning_tokens=300)))
        self.assertEqual((u.calls, u.reasoning_tokens), (1, 300))
        self.assertAlmostEqual(u.cost_usd, (1000 * 1.0 + 500 * 10.0) / 1e6)

    def test_env_parsing_ignores_comments_and_quotes(self):
        p = Path(self.id().replace(".", "_") + ".env")
        try:
            p.write_text('# comment\nAZURE_OPENAI_DEPLOYMENT="gpt-5.4-mini"\n', encoding="utf-8")
            self.assertEqual(L.load_env(p)["AZURE_OPENAI_DEPLOYMENT"], "gpt-5.4-mini")
        finally:
            p.unlink()


if __name__ == "__main__":
    unittest.main()
