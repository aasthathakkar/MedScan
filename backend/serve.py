"""
One server for everything MedScan exposes on AWS.

  /mcp, /v1/..., /health   -> the MCP server for AI agents (medscan_mcp, API-key protected)
  everything else          -> the website's API (main.py: /symptoms, /scan, /check, ...)

Locally you can still run either one on its own:
  uvicorn main:app --reload --port 8000          # website API only
  python -m medscan_mcp                          # MCP server only
  uvicorn serve:app --port 8080                  # both, as on AWS
"""

from main import app as web_app
from medscan_mcp.server import create_app

mcp_app = create_app()

MCP_PATHS = ("/mcp", "/health")
MCP_PREFIXES = ("/mcp/", "/v1/")


def _is_mcp(path: str) -> bool:
    return path in MCP_PATHS or path.startswith(MCP_PREFIXES)


async def app(scope, receive, send):
    if scope["type"] == "lifespan":
        # The MCP server needs its startup/shutdown (session manager); the
        # website API has none, so the MCP app handles lifespan for both.
        await mcp_app(scope, receive, send)
    elif _is_mcp(scope.get("path", "")):
        await mcp_app(scope, receive, send)
    else:
        await web_app(scope, receive, send)
