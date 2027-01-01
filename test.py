import asyncio
import json
import sys
from pathlib import Path

from fastmcp import Client

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mcp_servers.pipeline_server import mcp as pipeline_mcp
from mcp_servers.report_server import mcp as report_mcp


async def main() -> None:
    async with Client(pipeline_mcp) as client:
        tools = await client.list_tools()
        print("Pipeline MCP tools:", [t.name for t in tools])
        res = await client.call_tool(
            "parse_lab_input_tool",
            {"file_path": str(PROJECT_ROOT / "lab.docx")},
        )
        print("parse_lab_input_tool result:", str(res)[:300])

    async with Client(report_mcp) as client:
        tools = await client.list_tools()
        print("Report MCP tools:", [t.name for t in tools])
        templates = await client.call_tool("list_report_templates", {})
        print("list_report_templates:", templates)


if __name__ == "__main__":
    asyncio.run(main())
