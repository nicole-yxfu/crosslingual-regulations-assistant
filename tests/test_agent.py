"""The agent's tools and trace parsing, without models or API calls."""

import json
import sys
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

try:
    import agent as AG  # noqa: E402
except ImportError:          # CI installs no LangChain / pydantic
    AG = None
import evaluate as E  # noqa: E402


@unittest.skipIf(AG is None, "agent dependencies not installed")
class AgentTools(unittest.TestCase):
    def test_version_tool_cites_the_right_paragraph_of_section_30(self):
        self.assertEqual(AG.Tools.get_applicable_po(None)["citation_chunk"], "po_msc_cl_2024:§30:Abs1")
        old = AG.Tools.get_applicable_po("2023-10", None)
        self.assertEqual((old["po_version"], old["citation_chunk"]), ("2017", "po_msc_cl_2024:§30:Abs3"))
        self.assertEqual(AG.Tools.get_applicable_po("2023-10", True)["citation_chunk"], "po_msc_cl_2024:§30:Abs2")

    def test_search_filter_equals_the_pipeline_filter(self):
        try:
            tools = AG.Tools()
        except FileNotFoundError:
            self.skipTest("corpus not built")
        for version, enrolled in (("2024", None), ("2017", "2023-10")):
            q = {"enrollment_date": enrolled, "switched_to_new_po": None}
            self.assertEqual(tools.allowed(version),
                             E.allowed_ids(q, tools.chunks, date(2026, 11, 24), True, "msc_cl"))

    def test_trace_maps_parallel_tool_calls_to_their_results(self):
        ai = SimpleNamespace(type="ai", usage_metadata={"input_tokens": 100, "output_tokens": 10}, tool_calls=[
            {"name": "search_regulations", "args": {"query": "A"}, "id": "c1"},
            {"name": "get_modules", "args": {"po_version": "2024"}, "id": "c2"}])
        t2 = SimpleNamespace(type="tool", tool_call_id="c2", content=json.dumps({"citation_chunk": "anlage"}))
        t1 = SimpleNamespace(type="tool", tool_call_id="c1", content=json.dumps(
            {"passages": [{"chunk_id": "x"}, {"chunk_id": "y"}]}))
        final = SimpleNamespace(model_dump=lambda: {"answerable": True, "answer": "ok", "citations": [], "missing": ""})
        rec = AG.trace_record({"qid": "q1", "lang": "en", "text": "?"}, {"messages": [ai, t2, t1],
                              "structured_response": final}, 1.0, False, "fake", 1.0, 1.0)
        self.assertEqual([s.get("returned") for s in rec["steps"]], [["x", "y"], ["anlage"]])
        self.assertEqual(rec["retrieved"], ["anlage", "x", "y"])
        self.assertEqual((rec["n_tool_calls"], rec["prompt_tokens"]), (2, 100))

    def test_no_final_answer_is_a_refusal_with_a_reason(self):
        rec = AG.trace_record({"qid": "q1", "lang": "en", "text": "?"}, None, 1.0, True, "fake", 1.0, 1.0)
        self.assertFalse(rec["output"]["answerable"])
        self.assertIn("limit", rec["output"]["missing"])


if __name__ == "__main__":
    unittest.main()
