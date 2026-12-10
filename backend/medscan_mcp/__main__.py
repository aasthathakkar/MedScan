"""`python -m medscan_mcp` runs the server with uvicorn on $PORT (default 8080)."""

import os

import uvicorn

if __name__ == "__main__":
    uvicorn.run("medscan_mcp.app:app", host=os.environ.get("HOST", "0.0.0.0"),
                port=int(os.environ.get("PORT", "8080")), proxy_headers=True,
                # Access logs would record ?api_key=... query strings; usage is
                # logged per tool call instead (medscan_mcp/auth.py).
                access_log=False)
