import hashlib
import os
import socket
import sys
import threading
import time
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

TEST_KEY = "msk_test_key_for_pytest"
TEST_CLIENT = "pytest"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def mcp_url():
    """Run the real MCP ASGI app with uvicorn on a free port."""
    os.environ.setdefault("MEDSCAN_ENABLE_OCR", "0")   # before the server module registers tools
    import uvicorn
    from medscan_mcp.auth import KeyStore
    from medscan_mcp.server import create_app

    keys = KeyStore(f"{TEST_CLIENT}:{hashlib.sha256(TEST_KEY.encode()).hexdigest()}", allow_anonymous=False)
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(create_app(keys), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=5)
