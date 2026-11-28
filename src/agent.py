"""A tool-using agent for multi-step questions (W6), with a JSONL trace per question.

    python src/agent.py ask "Ich habe 2023 angefangen, wie viele Wahlmodul-Credits brauche ich?" --enrolled 2023-10
    python src/agent.py run --split dev --type multi_step         # eval questions, answers + traces cached

LangGraph's prebuilt ReAct agent (gpt-5.4-mini) with three tools and nothing else:

  search_regulations(query, po_version)   German passages of the student's PO version, the
                                          exam-office page and the guide (program and version
                                          filter as in the pipeline; BGE-M3 top 20 -> reranker;
                                          the agent writes the query in German, so the reranker
                                          scores German against German, as in retrieval r2)
  get_applicable_po(enrollment_date, switched_to_new_po)   the § 30 rules (src/versions.py)
  get_modules(po_version, module, category)   the Anlage module table (src/modules.py, SQLite,
                                              parameterised queries)

At most MAX_TOOL_CALLS tool calls; then the agent must answer. The final answer has
the structure of src/answer.py (answerable / answer / citations / missing), but a
citation names a chunk id, which must be one that a tool returned in this run
(checked in src/eval_answer.py).

Trace: one JSON line per question with every step (tool, arguments, chunk ids
returned, tokens, seconds), the final answer, and totals. Public questions:
results/agent/; WhatsApp questions: data/local/agent/ (the trace contains the question).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

from pydantic import BaseModel, Field

from evaluate import EVAL_AS_OF, doc_programs
from versions import PO_2017, PO_2024, TRANSITION_SECTION, chunk_allowed, get_applicable_po

ROOT = Path(__file__).resolve().parent.parent
AGENT_DIR = ROOT / "results" / "agent"
LOCAL_AGENT_DIR = ROOT / "data" / "local" / "agent"
MAX_TOOL_CALLS = 5
SEARCH_K, SEARCH_DEPTH = 5, 20
PROGRAM = "msc_cl"
VERSION_DOC = {"2017": PO_2017, "2024": PO_2024}

SYSTEM = """You answer questions from students of the M.Sc. Computational Linguistics at the University of Stuttgart about their examination regulations, using tools.

Tools:
- get_applicable_po: which PO version applies to the student (rule-based). Call it first when the version matters and the student's enrollment is known; without an enrollment date the current PO 2024 applies.
- search_regulations: search the German regulation texts of one PO version. Write the query in German, in the words of a regulation (e.g. "Wiederholung nicht bestandener Prüfungen", "Bearbeitungsfrist Masterarbeit"). Search again with other words or for another part of the question if a result does not contain what you need.
- get_modules: the official module table (compulsory / elective modules, ECTS, semesters, form of assessment) of one PO version.

Rules:
1. Use only what the tools return. Do not use outside knowledge.
2. You have at most {max_calls} tool calls. Then answer with what you have.
3. Answer in {language}, short and direct. Cite the chunk_id of every passage you rely on, with a quote copied character for character (one continuous excerpt, German as in the passage, no "..."). For facts from get_modules cite its citation_chunk and quote the module name.
4. If the tool results do not contain what is asked, set answerable to false and say what is missing. Do not answer from a regulation of another study program.
5. Sources have ranks: binding regulation > exam-office page > student guide. If a lower source contradicts a regulation, follow the regulation and point out the contradiction."""

LANG_NAMES = {"zh": "Chinese", "en": "English", "de": "German"}
# The final structured answer is a separate LLM call that does not see the agent's system
# prompt (LangGraph). Without this prompt, 8 of 21 English test questions were answered in
# German (the tool results are German). Fixed 2026-11-28; the first run is kept and reported.
FINAL_PROMPT = SYSTEM + """

Now write the final answer from the tool results above. `answer` must be in {language}."""


class Citation(BaseModel):
    chunk_id: str = Field(description="chunk_id of a passage returned by a tool")
    quote: str = Field(description="verbatim German excerpt from that passage")


class FinalAnswer(BaseModel):
    answerable: bool
    answer: str
    citations: list[Citation]
    missing: str


# ---------------------------------------------------------------- tools

class Tools:
    """The three tools; the search models are loaded once, on first use."""

    def __init__(self):
        from retrieval import load_chunks

        self.chunks = load_chunks()
        self.by_id = {c["chunk_id"]: c for c in self.chunks}
        self.programs = doc_programs()
        self._dense = self._rerank = None

    def allowed(self, po_version: str) -> set[str]:
        doc = VERSION_DOC[po_version]
        return {c["chunk_id"] for c in self.chunks
                if chunk_allowed(c, doc) and self.programs.get(c["doc_id"]) in (PROGRAM, "all")}

    def load_search(self) -> None:
        """Load BGE-M3 and the reranker. Call it in the main thread: LangGraph runs tools in worker
        threads, and loading a model there fails ("Cannot copy out of meta tensor")."""
        if self._dense is None:
            from retrieval import BgeM3, Reranker, chunk_text
            self._dense = BgeM3(self.chunks, fp16=True)
            self._rerank = Reranker(self._dense, self.chunks, depth=SEARCH_DEPTH)
            # warm-up: the first real MPS computation takes 15-25 s, later searches 1.5-4 s. It must
            # bypass the score cache (a cached warm-up query computed nothing and warmed nothing)
            texts = [chunk_text(c) for c in self.chunks[:8]]
            self._rerank.model.predict([("Prüfung", t) for t in texts], batch_size=4, show_progress_bar=False)
            self._dense.model.encode(["Prüfungsordnung"], normalize_embeddings=True, show_progress_bar=False)

    def search_regulations(self, query: str, po_version: str = "2024") -> dict:
        if po_version not in VERSION_DOC:
            return {"error": "po_version must be '2017' or '2024'"}
        self.load_search()
        top = self._rerank.search(query, k=SEARCH_K, allowed=self.allowed(po_version))
        return {"po_version": po_version, "passages": [
            {"chunk_id": cid, "citation": self.by_id[cid]["citation"],
             "source": self.by_id[cid].get("source_tier"),
             "text": " ".join(self.by_id[cid]["text"].split())[:1500]} for cid, _ in top]}

    @staticmethod
    def get_applicable_po(enrollment_date: str | None = None, switched_to_new_po: bool | None = None) -> dict:
        a = get_applicable_po(enrollment_date or None, switched_to_new_po, as_of=EVAL_AS_OF)
        return {"po_version": "2017" if a.doc_id == PO_2017 else "2024", "reason": a.reason, "basis": a.citation,
                "citation_chunk": f"{PO_2024}:{TRANSITION_SECTION}:Abs{transition_absatz(enrollment_date, a.doc_id)}"}

    @staticmethod
    def get_modules(po_version: str = "2024", module: str | None = None, category: str | None = None) -> dict:
        from modules import get_modules
        return get_modules(po_version, module, category)


def transition_absatz(enrollment_date: str | None, applicable: str) -> str:
    """§ 30 Abs. 1 (no enrollment date: the PO in force), Abs. 2 (PO 2024 by enrollment or switch), Abs. 3 (PO 2017)."""
    return "1" if enrollment_date is None else "2" if applicable == PO_2024 else "3"


def langchain_tools(t: Tools) -> list:
    from langchain_core.tools import tool

    @tool
    def search_regulations(query: str, po_version: str = "2024") -> str:
        """Search the regulation texts of one PO version ("2017" or "2024"). Query in German, in the words of
        a regulation. Returns up to 5 passages with chunk_id, citation, source tier and text."""
        return json.dumps(t.search_regulations(query, po_version), ensure_ascii=False)

    @tool
    def get_applicable_po(enrollment_date: str | None = None, switched_to_new_po: bool | None = None) -> str:
        """Which PO version applies (rule-based, § 30 PO 2024). enrollment_date "YYYY-MM" or null if unknown;
        switched_to_new_po true if the student applied to switch to PO 2024."""
        return json.dumps(t.get_applicable_po(enrollment_date, switched_to_new_po), ensure_ascii=False)

    @tool
    def get_modules(po_version: str = "2024", module: str | None = None, category: str | None = None) -> str:
        """Module table (Anlage) of one PO version: modules, compulsory or elective, semesters, assessment,
        ECTS, and ECTS totals per category. module: part of a name; category: compulsory, elective,
        key_competence or thesis."""
        return json.dumps(t.get_modules(po_version, module, category), ensure_ascii=False)

    return [search_regulations, get_applicable_po, get_modules]


# ---------------------------------------------------------------- agent

def timing_handler():
    """LangChain callback that records how long every LLM call and tool call takes."""
    from langchain_core.callbacks import BaseCallbackHandler

    class Timing(BaseCallbackHandler):
        def __init__(self):
            self.events, self._start = [], {}

        def on_chat_model_start(self, serialized, messages, *, run_id, **kw):
            self._start[run_id] = ("llm", None, time.time())

        def on_llm_end(self, response, *, run_id, **kw):
            self._close(run_id)

        def on_tool_start(self, serialized, input_str, *, run_id, **kw):
            self._start[run_id] = ("tool", (serialized or {}).get("name"), time.time())

        def on_tool_end(self, output, *, run_id, **kw):
            self._close(run_id)

        def _close(self, run_id):
            if run_id in self._start:
                kind, name, t0 = self._start.pop(run_id)
                self.events.append({"kind": kind, "name": name, "seconds": round(time.time() - t0, 2)})

    return Timing()


def student_line(q: dict) -> str:
    if q.get("enrollment_date") is None:
        return "Student: M.Sc. Computational Linguistics. No enrollment date given."
    switched = {True: "applied to switch to PO 2024", False: "did not switch", None: "no switch mentioned"}
    return (f"Student: M.Sc. Computational Linguistics. Enrolled {q['enrollment_date']}, "
            f"{switched[q.get('switched_to_new_po')]}.")


class Agent:
    def __init__(self, deployment: str | None = None):
        from langchain_openai import ChatOpenAI
        from langgraph.prebuilt import create_react_agent

        from llm import DEFAULT_DEPLOYMENT, load_env, prices

        env = load_env()
        self.deployment = deployment or env.get("AZURE_OPENAI_DEPLOYMENT", DEFAULT_DEPLOYMENT)
        self.price_in, self.price_out = prices(self.deployment, env)
        self.model = ChatOpenAI(model=self.deployment, api_key=env["AZURE_OPENAI_API_KEY"],
                                base_url=env["AZURE_OPENAI_ENDPOINT"].rstrip("/") + "/openai/v1/",
                                reasoning_effort="low", timeout=90, max_retries=5)
        self.tools = Tools()
        self.tools.load_search()
        self.graph_for = lambda language: create_react_agent(
            self.model, langchain_tools(self.tools),
            prompt=SYSTEM.format(max_calls=MAX_TOOL_CALLS, language=language),
            response_format=(FINAL_PROMPT.format(max_calls=MAX_TOOL_CALLS, language=language), FinalAnswer))

    def ask(self, q: dict) -> dict:
        from langgraph.errors import GraphRecursionError

        graph = self.graph_for(LANG_NAMES[q["lang"]])
        user = f"{student_line(q)}\n\nQuestion: {q['text']}"
        t0 = time.time()
        # one tool call = an agent step + a tool step; + the final answer step
        timing = timing_handler()
        config = {"recursion_limit": 2 * MAX_TOOL_CALLS + 2, "callbacks": [timing]}
        hit_limit = False
        try:
            state = graph.invoke({"messages": [("user", user)]}, config=config)
        except GraphRecursionError:
            hit_limit, state = True, None
        seconds = round(time.time() - t0, 2)
        rec = trace_record(q, state, seconds, hit_limit, self.deployment, self.price_in, self.price_out)
        rec["timings"] = timing.events
        return rec


def trace_record(q: dict, state: dict | None, seconds: float, hit_limit: bool, deployment: str,
                 price_in: float, price_out: float) -> dict:
    steps, retrieved, tin, tout, by_call = [], [], 0, 0, {}
    for m in (state or {}).get("messages", []):
        usage = getattr(m, "usage_metadata", None) or {}
        tin += usage.get("input_tokens", 0)
        tout += usage.get("output_tokens", 0)
        if m.type == "ai" and getattr(m, "tool_calls", None):
            for tc in m.tool_calls:      # one AI message can request several tools at once
                steps.append({"tool": tc["name"], "args": tc["args"]})
                by_call[tc.get("id")] = steps[-1]
        elif m.type == "tool":
            try:
                result = json.loads(m.content)
            except (json.JSONDecodeError, TypeError):
                result = {}
            ids = [p["chunk_id"] for p in result.get("passages", [])]
            if result.get("citation_chunk"):
                ids.append(result["citation_chunk"])
            retrieved += [i for i in ids if i not in retrieved]
            step = by_call.get(getattr(m, "tool_call_id", None)) or (steps[-1] if steps else None)
            if step is not None:
                step["returned"] = ids
    final = (state or {}).get("structured_response")
    output = final.model_dump() if final else {
        "answerable": False, "answer": "", "citations": [],
        "missing": "no final answer (tool-call limit reached)" if hit_limit else "no final answer"}
    return {"qid": q.get("qid"), "lang": q["lang"], "source": q.get("source"), "type": q.get("type"),
            "deployment": deployment, "mode": "agent", "prompt_hash": agent_hash(q), "retrieved": retrieved,
            "output": output, "steps": steps, "n_tool_calls": len(steps), "hit_limit": hit_limit,
            "prompt_tokens": tin, "completion_tokens": tout,
            "cost_usd": round((tin * price_in + tout * price_out) / 1e6, 5), "latency_s": seconds}


def agent_hash(q: dict) -> str:
    key = json.dumps([SYSTEM, FINAL_PROMPT, MAX_TOOL_CALLS, SEARCH_K, SEARCH_DEPTH, q["text"], q["lang"], q.get("enrollment_date"),
                      q.get("switched_to_new_po")], ensure_ascii=False)
    return hashlib.sha256(key.encode()).hexdigest()[:12]


def traces_path(deployment: str, private: bool) -> Path:
    return (LOCAL_AGENT_DIR if private else AGENT_DIR) / f"{deployment}_traces.jsonl"


def load_traces(deployment: str) -> dict[tuple[str, str, str], dict]:
    out = {}
    for private in (False, True):
        p = traces_path(deployment, private)
        if p.exists():
            with p.open(encoding="utf-8") as f:
                for r in map(json.loads, f):
                    out[(r["qid"], r["lang"], r["prompt_hash"])] = r
    return out


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ask")
    a.add_argument("question")
    a.add_argument("--lang", default="de", choices=list(LANG_NAMES))
    a.add_argument("--enrolled", default=None)
    a.add_argument("--switched", action="store_true")
    r = sub.add_parser("run")
    r.add_argument("--split", choices=["dev", "test", "all"], default="dev")
    r.add_argument("--type", default="multi_step", help="question type to run (default multi_step; 'any' for all)")
    r.add_argument("--limit", type=int, default=None)
    r.add_argument("--model", default=None)
    args = p.parse_args(argv)

    agent = Agent(getattr(args, "model", None))
    if args.cmd == "ask":
        q = {"qid": None, "lang": args.lang, "text": args.question, "enrollment_date": args.enrolled,
             "switched_to_new_po": True if args.switched else None}
        rec = agent.ask(q)
        print(json.dumps({k: rec[k] for k in ("steps", "output", "n_tool_calls", "cost_usd", "latency_s")},
                         ensure_ascii=False, indent=1))
        return 0

    from answer import load_split
    from eval_questions import is_private
    questions = [q for q in load_split(args.split) if args.type == "any" or q["type"] == args.type][: args.limit]
    done = load_traces(agent.deployment)
    new = 0
    for q in questions:
        if (q["qid"], q["lang"], agent_hash(q)) in done:
            continue
        try:
            rec = agent.ask(q)
        except Exception as e:   # e.g. a network drop after the SDK's retries: skip, a re-run fills it in
            print(f"  {q['qid']}/{q['lang']}: FAILED ({type(e).__name__}: {str(e)[:80]}), not cached", flush=True)
            continue
        path = traces_path(agent.deployment, is_private(q))
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        new += 1
        print(f"  {q['qid']}/{q['lang']}: {rec['n_tool_calls']} tool calls, {rec['latency_s']} s, "
              f"${rec['cost_usd']:.4f}{' (limit)' if rec['hit_limit'] else ''}", flush=True)
    print(f"{len(questions)} questions, {new} new")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
