"""The agent's three tools as an MCP server (W7), for Claude Desktop or any MCP client.

    python src/mcp_server.py                  # stdio server
    python scripts/check_mcp.py               # start it as a client would, list and call the tools

Tools (the same functions src/agent.py uses, so answers in Claude Desktop rest on
the same filters and data as the evaluated agent):

  search_regulations(query, po_version)   German passages of one PO version + exam-office page + guide
  get_applicable_po(enrollment_date, switched_to_new_po)   § 30 rules, no LLM
  get_modules(po_version, module, category)   module table from the Anlage (SQLite, parameterised)

All tools are read-only. BGE-M3 and the reranker are loaded and warmed up before the
server starts (about 40 s on an 8 GB Mac): loading them later, inside a worker
thread, fails, and the first cold search would take 15-25 s.

Claude Desktop (claude_desktop_config.json):
  "mcpServers": {"stuttgart-cl-regulations": {
      "command": "<python>", "args": ["<repo>/src/mcp_server.py"]}}
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from agent import Tools  # noqa: E402

INSTRUCTIONS = """Examination regulations of the M.Sc. Computational Linguistics, University of Stuttgart.
Answer only from what the tools return, cite the chunk_id or citation of every passage you use, and quote the German text.
First call get_applicable_po when the student's enrollment date matters (no date: PO 2024).
Write search queries in German, in the words of a regulation. The binding regulation outranks the exam-office page and the student guide.
If the tools do not return the answer, say so instead of guessing."""


def build_server(tools: Tools):
    from mcp.server.mcpserver import MCPServer
    from mcp.types import ToolAnnotations

    server = MCPServer(name="stuttgart-cl-regulations", instructions=INSTRUCTIONS, version="0.2")
    read_only = ToolAnnotations(readOnlyHint=True, openWorldHint=False)

    @server.tool(annotations=read_only)
    def search_regulations(query: str, po_version: str = "2024") -> dict:
        """Search the regulation texts of one PO version ("2017" or "2024"); query in German. Returns up to
        5 passages with chunk_id, citation (e.g. "§ 19 Abs. 2 PO M.Sc. CL 2024"), source tier and text."""
        return tools.search_regulations(query, po_version)

    @server.tool(annotations=read_only)
    def get_applicable_po(enrollment_date: str | None = None, switched_to_new_po: bool | None = None) -> dict:
        """Which PO version applies to a student (rule-based, § 30 PO 2024). enrollment_date "YYYY-MM" or
        omitted; switched_to_new_po true if the student applied to switch to PO 2024."""
        return tools.get_applicable_po(enrollment_date, switched_to_new_po)

    @server.tool(annotations=read_only)
    def get_modules(po_version: str = "2024", module: str | None = None, category: str | None = None) -> dict:
        """Module table (Anlage) of one PO version: compulsory and elective modules, semesters, form of
        assessment, ECTS and totals. module: part of a name; category: compulsory, elective,
        key_competence or thesis."""
        return tools.get_modules(po_version, module, category)

    return server


def main() -> int:
    tools = Tools()
    if "--no-search" not in sys.argv:      # tests of the other two tools skip the 40 s model start
        tools.load_search()
    build_server(tools).run("stdio")
    return 0


if __name__ == "__main__":
    sys.exit(main())
