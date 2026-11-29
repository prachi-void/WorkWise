"""Optional policy-search MCP client; launches only the bundled local server."""
import asyncio
import json
import os
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from .config import BASE_DIR

async def _search(query):
    params = StdioServerParameters(command=sys.executable, args=["-m", "app.mcp_server"],
                                   cwd=BASE_DIR, env=dict(os.environ))
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool("search_policies", {"query": query})
            if result.isError:
                raise RuntimeError("MCP tool failed")
            if result.structuredContent is not None:
                value = result.structuredContent
                return value.get("result", value) if isinstance(value, dict) else value
            blocks = [json.loads(block.text) for block in result.content if block.type == "text"]
            if len(blocks) == 1 and isinstance(blocks[0], list):
                return blocks[0]
            return blocks

def search_policies(query):
    return asyncio.run(asyncio.wait_for(_search(query), timeout=30))
