"""ASGI entrypoint: `uvicorn medscan_mcp.app:app --host 0.0.0.0 --port 8080`."""

from .server import create_app

app = create_app()
