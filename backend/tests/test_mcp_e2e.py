"""End-to-end: a real MCP client talks to the server over Streamable HTTP."""

import httpx
import pytest
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.shared._httpx_utils import create_mcp_http_client

from conftest import TEST_CLIENT, TEST_KEY

pytestmark = pytest.mark.anyio

EXPECTED_TOOLS = {"check_medicine_safety", "get_medicine_info", "search_medicines",
                  "check_expiry", "analyze_label_text", "suggest_medicines_for_symptoms"}


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _client(url: str, key: str = TEST_KEY) -> Client:
    http = create_mcp_http_client(headers={"Authorization": f"Bearer {key}"})
    return Client(streamable_http_client(f"{url}/mcp", http_client=http))


def _data(result):
    sc = result.structured_content
    return sc["result"] if set(sc) == {"result"} else sc


async def test_lists_tools_with_annotations(mcp_url):
    async with _client(mcp_url) as client:
        tools = (await client.list_tools()).tools
        assert {t.name for t in tools} == EXPECTED_TOOLS
        for t in tools:
            assert t.annotations.read_only_hint is True
            assert t.description


async def test_safety_tool(mcp_url):
    async with _client(mcp_url) as client:
        result = await client.call_tool("check_medicine_safety",
                                        {"medicine": "Combiflam", "age": 30, "other_medicines": ["Ecosprin"]})
        assert not result.is_error
        data = _data(result)
        assert data["safe"] is False
        assert data["resolved_as"]["generic"] == "ibuprofen"
        assert "NOT medical advice" in data["disclaimer"]


async def test_label_tool(mcp_url):
    async with _client(mcp_url) as client:
        result = await client.call_tool("analyze_label_text", {
            "label_text": "CROCIN Paracetamol 500mg MFG JAN 2024 EXP DEC 2026", "as_of": "2026-12-07"})
        data = _data(result)
        assert data["matched_ingredient"] == "paracetamol"
        assert data["expiry_status"] == "expiring_soon"


async def test_bad_input_is_tool_error_not_crash(mcp_url):
    async with _client(mcp_url) as client:
        result = await client.call_tool("check_expiry", {"label_text": "EXP 12/2026", "as_of": "tomorrow"})
        assert result.is_error


async def test_rejects_wrong_key(mcp_url):
    r = httpx.post(f"{mcp_url}/mcp", headers={"Authorization": "Bearer wrong"},
                   json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert r.status_code == 401
    assert httpx.post(f"{mcp_url}/v1/tools/search_medicines", json={}).status_code == 401


async def test_health_needs_no_key(mcp_url):
    r = httpx.get(f"{mcp_url}/health")
    assert r.status_code == 200 and set(r.json()["tools"]) == EXPECTED_TOOLS


async def test_rest_api(mcp_url):
    h = {"X-API-Key": TEST_KEY}
    r = httpx.post(f"{mcp_url}/v1/tools/get_medicine_info", headers=h, json={"name": "Dolo 650"})
    assert r.status_code == 200 and r.json()["medicine"]["name"] == "paracetamol"
    r = httpx.post(f"{mcp_url}/v1/tools/check_medicine_safety", headers=h, json={"medicine": ""})
    assert r.status_code == 400
    assert httpx.post(f"{mcp_url}/v1/tools/nope", headers=h, json={}).status_code == 404


async def test_usage_is_logged_per_client(mcp_url):
    import logging
    from medscan_mcp.auth import usage_log

    lines = []
    handler = logging.Handler()
    handler.emit = lambda record: lines.append(record.getMessage())
    usage_log.addHandler(handler)
    try:
        async with _client(mcp_url) as client:
            await client.call_tool("search_medicines", {"query": "acidity"})
    finally:
        usage_log.removeHandler(handler)
    out = "\n".join(lines)
    assert f'"client": "{TEST_CLIENT}"' in out and '"tool": "search_medicines"' in out


@pytest.mark.parametrize("url", [
    "http://example.com/a.png",          # not https
    "https://127.0.0.1/a.png",           # loopback
    "https://169.254.169.254/latest",    # cloud metadata
    "https://10.0.0.5/a.png",            # private network
    "https://localhost/a.png",
])
async def test_image_url_cannot_reach_private_networks(url):
    from mcp.server.mcpserver.exceptions import ToolError
    from medscan_mcp.server import _fetch_image
    with pytest.raises(ToolError):
        await _fetch_image(url)
