"""serve.py: one server, two apps. Agent paths go to the MCP server, the rest to the website API."""
import os

import httpx
import pytest

os.environ.setdefault("SUPABASE_URL", "https://test.supabase.co")
os.environ.setdefault("SUPABASE_SERVICE_KEY", "sb_secret_test")
os.environ.setdefault("MEDSCAN_ENABLE_OCR", "0")

import serve  # noqa: E402


@pytest.mark.parametrize("path,expected", [
    ("/mcp", True), ("/mcp/", True), ("/health", True), ("/v1/tools", True),
    ("/v1/tools/check_expiry", True),
    ("/", False), ("/symptoms", False), ("/scan", False), ("/check", False),
    ("/medicines", False), ("/medicines/crocin", False), ("/history", False),
    ("/mcpx", False), ("/healthz", False),
])
def test_routing(path, expected):
    assert serve._is_mcp(path) is expected


@pytest.mark.anyio
async def test_both_apps_answer_through_one_server():
    transport = httpx.ASGITransport(app=serve.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        web = await c.get("/")
        assert web.status_code == 200 and web.json()["model_loaded"] is True
        check = await c.post("/check", json={"medicine": "Crocin", "other_medicines": ["Combiflam"]})
        assert check.json()["safe"] is False
        # The MCP side is key-protected; no key means 401, not the website's 404
        assert (await c.post("/mcp")).status_code == 401
        # Signed-in website routes still demand a login
        assert (await c.post("/symptoms", json={"text": "fever"})).status_code == 401


@pytest.fixture
def anyio_backend():
    return "asyncio"
