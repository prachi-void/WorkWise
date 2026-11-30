"""Local stdio MCP server exposing read-only demo policy search only."""
from mcp.server.fastmcp import FastMCP
from app.retriever import Retriever

server = FastMCP("Acme policy search")
_retriever = None

@server.tool()
def search_policies(query: str) -> list:
    """Search the Acme demo policy documents for a policy question."""
    global _retriever
    if _retriever is None:
        _retriever = Retriever()
    return _retriever.search(query)

if __name__ == "__main__":
    server.run(transport="stdio")
