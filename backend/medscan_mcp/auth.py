"""
API-key auth and per-call usage logging for the MedScan MCP server.

Keys
----
Each client (Agensi, you, a tester) gets its own random key. The server only
stores SHA-256 hashes, read from the MEDSCAN_API_KEYS environment variable:

    MEDSCAN_API_KEYS="agensi:<sha256 hex>,aastha:<sha256 hex>"

Create keys with `python scripts/manage_keys.py new <client-id>`.

Clients send the key as `Authorization: Bearer <key>` (preferred),
`X-API-Key: <key>`, or `?api_key=<key>` for clients that cannot set headers.

Set MEDSCAN_ALLOW_ANONYMOUS=1 to skip auth for local development only.

Usage logs
----------
Every tool call writes one JSON line to stdout (CloudWatch Logs on AWS):

    {"event": "tool_call", "client": "agensi", "tool": "check_medicine_safety",
     "ok": true, "status": "ok", "ms": 4.1, "via": "mcp"}

Only the client id and tool name are logged, never the medicine names, ages
or label text in the request. docs/MCP.md has the CloudWatch Logs Insights query that totals calls per
client per month for invoicing.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import sys
import time
from typing import Any, Dict, Optional
from urllib.parse import parse_qs

PROTECTED_PREFIXES = ("/mcp", "/v1")
_STATE_KEY = "medscan_client"

usage_log = logging.getLogger("medscan.usage")
if not usage_log.handlers:
    _h = logging.StreamHandler(sys.stdout)
    _h.setFormatter(logging.Formatter("%(message)s"))
    usage_log.addHandler(_h)
    usage_log.setLevel(logging.INFO)
    usage_log.propagate = False  # exactly one line per call, so billing counts stay exact


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


class KeyStore:
    def __init__(self, spec: Optional[str] = None, allow_anonymous: Optional[bool] = None):
        spec = os.environ.get("MEDSCAN_API_KEYS", "") if spec is None else spec
        if allow_anonymous is None:
            allow_anonymous = os.environ.get("MEDSCAN_ALLOW_ANONYMOUS") == "1"
        self.allow_anonymous = allow_anonymous
        self._hashes: Dict[str, str] = {}  # hash -> client id
        for entry in filter(None, (e.strip() for e in spec.split(","))):
            client, _, digest = entry.partition(":")
            digest = digest.strip().lower()
            if not client or len(digest) != 64:
                raise ValueError(f"Bad MEDSCAN_API_KEYS entry for {client or '?'}: expected client:<sha256 hex>")
            self._hashes[digest] = client.strip()

    @property
    def configured(self) -> bool:
        return bool(self._hashes)

    def verify(self, key: Optional[str]) -> Optional[str]:
        """Client id for a valid key, else None. Constant-time per stored hash."""
        if not key:
            return None
        digest = hash_key(key)
        found = None
        for stored, client in self._hashes.items():
            if hmac.compare_digest(stored, digest):
                found = client
        return found


def _extract_key(scope: dict) -> Optional[str]:
    headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
    auth = headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    if headers.get("x-api-key"):
        return headers["x-api-key"].strip()
    qs = parse_qs(scope.get("query_string", b"").decode("latin-1"))
    if qs.get("api_key"):
        return qs["api_key"][0].strip()
    return None


class APIKeyMiddleware:
    """ASGI middleware: rejects requests to /mcp and /v1 without a valid key,
    and records the caller's client id on the request state."""

    def __init__(self, app, keys: KeyStore):
        self.app = app
        self.keys = keys

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope.get("path", "").startswith(PROTECTED_PREFIXES):
            return await self.app(scope, receive, send)
        if self.keys.allow_anonymous and not self.keys.configured:
            client = "anonymous"
        else:
            client = self.keys.verify(_extract_key(scope))
        if client is None:
            body = json.dumps({
                "error": "unauthorized",
                "message": "Missing or invalid API key. Send it as 'Authorization: Bearer <key>'.",
            }).encode()
            await send({"type": "http.response.start", "status": 401, "headers": [
                (b"content-type", b"application/json"),
                (b"www-authenticate", b'Bearer realm="medscan"'),
                (b"content-length", str(len(body)).encode()),
            ]})
            await send({"type": "http.response.body", "body": body})
            return
        scope.setdefault("state", {})[_STATE_KEY] = client
        await self.app(scope, receive, send)


def client_from_request(request: Any) -> str:
    state = getattr(request, "state", None)
    return getattr(state, _STATE_KEY, None) or "unknown"


def log_call(client: str, tool: Optional[str], ok: bool, started: float, via: str,
             error: Optional[str] = None) -> None:
    record = {"event": "tool_call", "client": client, "tool": tool, "ok": ok,
              "status": "ok" if ok else "error",
              "ms": round((time.perf_counter() - started) * 1000, 1), "via": via}
    if error:
        record["error"] = error
    usage_log.info(json.dumps(record))


class UsageLoggingMiddleware:
    """MCP server middleware: one usage line per tools/call."""

    async def __call__(self, ctx, call_next):
        if ctx.method != "tools/call":
            return await call_next(ctx)
        tool = (ctx.params or {}).get("name")
        client = client_from_request(ctx.request)
        started = time.perf_counter()
        try:
            result = await call_next(ctx)
        except Exception as exc:
            log_call(client, tool, False, started, "mcp", type(exc).__name__)
            raise
        log_call(client, tool, not bool(getattr(result, "is_error", False)), started, "mcp")
        return result
