"""Start src/mcp_server.py over stdio as an MCP client would, list its tools and call them.

    python scripts/check_mcp.py              # all three tools (loads the models, ~1 min)
    python scripts/check_mcp.py --no-search  # only get_applicable_po and get_modules
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


async def check(search: bool) -> int:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    args = [str(ROOT / "src" / "mcp_server.py")] + ([] if search else ["--no-search"])
    params = StdioServerParameters(command=sys.executable, args=args, env={"TOKENIZERS_PARALLELISM": "false"})
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        tools = await session.list_tools()
        print("tools:", [t.name for t in tools.tools])
        calls = [("get_applicable_po", {"enrollment_date": "2023-10"}),
                 ("get_modules", {"po_version": "2017", "category": "compulsory"})]
        if search:
            calls.append(("search_regulations", {"query": "Wiederholung nicht bestandener Prüfungen",
                                                 "po_version": "2024"}))
        for name, arguments in calls:
            res = await session.call_tool(name, arguments)
            data = res.structured_content or json.loads(res.content[0].text)
            short = {k: data[k] for k in list(data)[:3]}
            print(f"{name}({arguments}) -> {json.dumps(short, ensure_ascii=False)[:220]}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(check("--no-search" not in sys.argv)))
