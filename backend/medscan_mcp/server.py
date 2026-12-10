"""
MedScan MCP server.

Exposes MedScan's medicine logic as MCP tools over Streamable HTTP, so any
MCP-capable agent (Claude, Cursor, Codex, an Agensi skill, ...) can call it.
The same tools are also available as plain JSON over HTTPS under /v1 for
clients that don't speak MCP.

Routes
  POST /mcp                 MCP endpoint (stateless, JSON responses)
  GET  /v1/tools            list tools with their input schemas
  POST /v1/tools/{name}     call a tool with a JSON object of arguments
  GET  /health              liveness check (no auth)

Run locally
  cd backend && MEDSCAN_ALLOW_ANONYMOUS=1 python -m medscan_mcp

Environment
  MEDSCAN_API_KEYS          client:sha256 pairs (see auth.py)
  MEDSCAN_ALLOW_ANONYMOUS   "1" = no key needed (local dev only)
  MEDSCAN_ENABLE_OCR        "0" hides scan_medicine_image (default: on if EasyOCR is installed)
  MEDSCAN_ENABLE_SYMPTOMS   "0" hides suggest_medicines_for_symptoms (default: on)
  MEDSCAN_ALLOWED_HOSTS     comma-separated Host values; enables DNS-rebinding protection
  PORT                      listen port for `python -m medscan_mcp` (default 8080)
"""

from __future__ import annotations

import base64
import binascii
import ipaddress
import json
import os
import socket
import time
from datetime import date
from typing import Annotated, Any, Dict, List, Optional
from urllib.parse import urljoin, urlsplit

import anyio
import httpx
from pydantic import Field
from starlette.requests import Request
from starlette.responses import JSONResponse

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations

from medscan_core import DISCLAIMER, __version__
from medscan_core import expiry as expiry_mod
from medscan_core import label_reader
from medscan_core import label as label_mod
from medscan_core import ocr as ocr_mod
from medscan_core import safety as safety_mod
from medscan_core import symptoms as symptoms_mod
from medscan_core.knowledge import core_name, get_kb

from .auth import APIKeyMiddleware, KeyStore, UsageLoggingMiddleware, client_from_request, log_call

MAX_BODY_BYTES = 6 * 1024 * 1024  # AWS Lambda Function URL request limit

INSTRUCTIONS = """\
MedScan gives information about medicines a person already has at home, with a
focus on Indian brands (Dolo, Crocin, Combiflam, Pan-40, ...). Brand names are
resolved to their active ingredient automatically.

How to use it well:
- To identify a medicine from a photo: if you can read the label yourself, call
  analyze_label_text with all the text you can see (name, ingredients, MFG/EXP
  dates). Use scan_medicine_image only if you cannot read the image.
- Before saying a medicine is OK to take, call check_medicine_safety with the
  person's age and every other medicine they take. It catches age limits,
  interactions and the same ingredient taken twice (e.g. Crocin + Dolo).
- Label results say how the medicine was identified ("identified_from"):
  "database" means full safety data; "label" means MedScan read the active
  ingredient off the label and knows what it is and what it's usually for
  (likely_uses, prescription_only), but has no interaction data for it;
  "none" means it could not tell. Pass on the "advice" list: it is written
  for the person and says what to do next (prescription only, expired, ask
  a pharmacist, retake the photo).
- "safe": null means MedScan cannot vouch for the combination. That is NOT
  the same as safe. Say so and suggest a pharmacist.
- Coverage: full safety data for about 26 common medicines and 117 Indian
  brands; what-it-is information for about 240 active ingredients. It is not
  a complete drug reference.
- Always pass on the disclaimer. Never present results as a diagnosis or a
  prescription, and tell the person to see a doctor for anything serious,
  for children, during pregnancy, or if symptoms persist.
"""

READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False,
                            idempotent_hint=True, open_world_hint=False)

mcp = MCPServer(
    name="medscan",
    title="MedScan",
    description="Medicine identification, expiry and safety checks for medicines you already have.",
    instructions=INSTRUCTIONS,
    version=__version__,
    website_url="https://github.com/aasthathakkar/MedScan",
    middleware=[UsageLoggingMiddleware()],
)


def _as_of(value: Optional[str]) -> Optional[date]:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ToolError("as_of must be a date in YYYY-MM-DD format.") from exc


AsOf = Annotated[Optional[str], Field(
    description="Date to compare the expiry against, YYYY-MM-DD. Default: today (India time).")]
LabelText = Annotated[str, Field(
    min_length=1, max_length=5000,
    description="All text read from the strip or box: brand, ingredients, MFG/EXP dates.")]


# --------------------------------------------------------------------------- tools

@mcp.tool(title="Check medicine safety", annotations=READ_ONLY, structured_output=True)
def check_medicine_safety(
    medicine: Annotated[str, Field(min_length=1, max_length=200,
                                   description="Medicine to check, generic or brand as printed, e.g. 'Dolo 650', 'ibuprofen'.")],
    age: Annotated[Optional[int], Field(ge=0, le=120, description="The person's age in years, if known.")] = None,
    other_medicines: Annotated[Optional[List[Annotated[str, Field(max_length=200)]]], Field(
        max_length=30, description="Other medicines the person is currently taking (brand or generic).")] = None,
) -> Dict[str, Any]:
    """Check if a medicine is suitable given the person's age and other medicines.

    Flags age limits, known interactions (including drug classes such as blood
    pressure medicines), and duplicate active ingredients (e.g. Crocin + Dolo
    are both paracetamol). Also returns warnings and side effects. safe=null
    means the medicine is not in MedScan's database, which is not the same as safe.
    """
    result = safety_mod.check(medicine, age=age, other_medicines=other_medicines or [])
    result["disclaimer"] = DISCLAIMER
    return result


@mcp.tool(title="Get medicine information", annotations=READ_ONLY, structured_output=True)
def get_medicine_info(
    name: Annotated[str, Field(min_length=1, max_length=200,
                               description="Generic or brand name, e.g. 'Combiflam', 'cetirizine'.")],
) -> Dict[str, Any]:
    """Look up one medicine: what it treats, side effects, warnings, minimum age,
    interactions, brand names, and whether it needs a prescription. For a
    combination brand (e.g. Combiflam = ibuprofen + paracetamol) every
    ingredient is listed."""
    kb = get_kb()
    match = kb.resolve(name)
    if match is None:
        suggestions = [m.name for m in kb.search(core_name(name), limit=5)]
        entry = label_reader.lookup(name)
        if entry:
            # Not in the full database, but the ingredient index knows what it is
            return {"found": False, "query": name, "in_ingredient_index": True,
                    "about": {**entry.to_dict(), "summary": label_reader.describe(entry, with_status=False)},
                    "requires_prescription": entry.prescription_only,
                    "note": "Basic information only. MedScan has no interaction or dosing data "
                            "for this medicine: suggest a pharmacist or the prescribing doctor.",
                    "did_you_mean": suggestions, "disclaimer": DISCLAIMER}
        return {"found": False, "query": name, "did_you_mean": suggestions, "disclaimer": DISCLAIMER}
    result = {"found": True, "query": name, "matched_text": match.matched_text,
              "match_type": match.kind, "ingredients": list(match.all_ingredients),
              "medicine": match.medicine.to_dict(), "disclaimer": DISCLAIMER}
    if match.kind == "combination":
        # Combination brand: give every ingredient's record, and say which
        # ingredients MedScan has no data for.
        result["ingredient_details"] = [kb.get(i).to_dict() for i in match.all_ingredients if kb.get(i)]
        result["ingredients_without_data"] = [i for i in match.all_ingredients if kb.get(i) is None]
    return result


@mcp.tool(title="Search medicines", annotations=READ_ONLY, structured_output=True)
def search_medicines(
    query: Annotated[str, Field(max_length=200, description=(
        "Name, brand or condition (e.g. 'acidity', 'allergy'). Empty lists everything."))] = "",
    limit: Annotated[int, Field(ge=1, le=50)] = 20,
) -> Dict[str, Any]:
    """Search MedScan's medicine knowledge base by name, brand or condition treated."""
    meds = get_kb().search(query, limit=limit)
    return {
        "query": query,
        "count": len(meds),
        "results": [{"name": m.name, "brands": list(m.brands[:6]), "treats": list(m.treats),
                     "requires_prescription": m.requires_prescription} for m in meds],
        "disclaimer": DISCLAIMER,
    }


@mcp.tool(title="Check expiry date", annotations=READ_ONLY, structured_output=True)
def check_expiry(label_text: LabelText, as_of: AsOf = None) -> Dict[str, Any]:
    """Find the expiry date in label text and say if the medicine is expired,
    expiring within 90 days, or valid. Distinguishes EXP from MFG dates and
    prices, and rejects implausible years from OCR misreads."""
    result = expiry_mod.parse_expiry(label_text, _as_of(as_of))
    result["disclaimer"] = DISCLAIMER
    return result


@mcp.tool(title="Identify medicine from label text", annotations=READ_ONLY, structured_output=True)
def analyze_label_text(label_text: LabelText, as_of: AsOf = None) -> Dict[str, Any]:
    """Identify a medicine from the text on its strip or box, and check its expiry.

    Preferred over scan_medicine_image when you can read the photo yourself.
    Include the composition line ("Each tablet contains ...") and any
    "Schedule H" / "Rx" marking. Resolves unfamiliar brands through the
    active ingredient printed on the label. Returns what the medicine is
    likely used for, whether it needs a prescription, the expiry, and an
    "advice" list of next steps for the person.
    """
    result = label_mod.analyze_label_text(label_text, _as_of(as_of))
    result["disclaimer"] = DISCLAIMER
    return result


def _host_ips(host: str, port: int) -> List[str]:
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    ips = sorted({info[4][0] for info in infos})
    for ip in ips:
        if not ipaddress.ip_address(ip).is_global:
            raise ToolError("image_url must point to a public internet address.")
    return ips


async def _fetch_image(url: str) -> bytes:
    """Download an image over HTTPS without letting the URL reach private
    networks: every hop is resolved, checked, and connected to by IP (with the
    original hostname for TLS), so DNS cannot be switched after the check."""
    for _ in range(4):
        parts = urlsplit(url)
        if parts.scheme != "https" or not parts.hostname:
            raise ToolError("image_url must be an https:// URL.")
        port = parts.port or 443
        ips = await anyio.to_thread.run_sync(_host_ips, parts.hostname, port)
        ip = ips[0]
        netloc = f"[{ip}]" if ":" in ip else ip
        pinned = parts._replace(netloc=f"{netloc}:{port}").geturl()
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=False) as client:
            host_header = parts.hostname + (f":{parts.port}" if parts.port else "")
            req = client.build_request("GET", pinned, headers={"Host": host_header},
                                       extensions={"sni_hostname": parts.hostname})
            resp = await client.send(req, stream=True)
            try:
                if resp.is_redirect:
                    url = urljoin(url, resp.headers.get("location", ""))
                    continue
                if resp.status_code != 200:
                    raise ToolError(f"Could not download image_url (HTTP {resp.status_code}).")
                buf = bytearray()
                async for chunk in resp.aiter_bytes():
                    buf += chunk
                    if len(buf) > ocr_mod.MAX_IMAGE_BYTES:
                        raise ToolError("Image too large (max 10 MB).")
                return bytes(buf)
            finally:
                await resp.aclose()
    raise ToolError("Too many redirects for image_url.")


async def scan_medicine_image(
    image_base64: Annotated[Optional[str], Field(
        description="The photo as base64 (PNG or JPEG, max about 4 MB). A data: URL is also accepted.")] = None,
    image_url: Annotated[Optional[str], Field(description="Public https:// URL of the photo.")] = None,
    as_of: AsOf = None,
) -> Dict[str, Any]:
    """Read a photo of a medicine strip or box with OCR, then identify the
    medicine and check its expiry. Slower than analyze_label_text: if you can
    read the label yourself, send the text there instead."""
    if bool(image_base64) == bool(image_url):
        raise ToolError("Send exactly one of image_base64 or image_url.")
    if image_base64:
        data = image_base64.split(",", 1)[1] if image_base64.startswith("data:") else image_base64
        try:
            raw = base64.b64decode(data, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ToolError("image_base64 is not valid base64.") from exc
    else:
        raw = await _fetch_image(image_url)
    ref = _as_of(as_of)
    try:
        result = await anyio.to_thread.run_sync(ocr_mod.scan_image, raw, ref)
    except ocr_mod.ImageError as exc:
        raise ToolError(str(exc)) from exc
    result["disclaimer"] = DISCLAIMER
    return result


def suggest_medicines_for_symptoms(
    symptoms: Annotated[str, Field(min_length=2, max_length=1000,
                                   description="Symptoms in plain words, English or Hinglish, e.g. 'fever and body ache', 'loose motions'.")],
    top_k: Annotated[int, Field(ge=1, le=5)] = 3,
    medicines_you_have: Annotated[Optional[List[str]], Field(
        max_length=10, description="Medicines the person already has, as written on the pack "
                                   "(brands or generics, e.g. ['Crocin', 'Combiflam']). Each gets a verdict.")] = None,
    age: Annotated[Optional[int], Field(ge=0, le=120, description="Age in years, if known. "
                                        "Leaves out medicines below their minimum age.")] = None,
) -> Dict[str, Any]:
    """Which common medicines are typically used for these symptoms.

    Informational only, never a prescription. MedScan first identifies the
    condition (fever, acidity, allergy, ...) and then lists medicines from its
    curated table for it. If `urgent` is set, the symptoms may be an emergency
    (chest pain, trouble breathing, stroke signs, ...): relay urgent.message
    and suggest nothing else. Empty matches otherwise means the symptoms are
    outside what MedScan covers (e.g. depression, UTI) or unclear: tell the
    person to see a doctor. low_signal=true means the match is weak. Tell the
    person to see a doctor if symptoms are severe, last more than a few days,
    or involve a child, pregnancy or a long-term illness.

    Each match has `fit` (0-1): how well it fits ALL the described symptoms
    (how clearly they were understood, whether it's a usual first choice,
    how many symptoms it covers, lower if prescription-only), with `covers`
    and `misses`. `your_medicines` judges medicines the person already has:
    verdict good_fit | partial | not_for_this | avoid | unknown, with a
    message. `notes` holds warnings such as two of their medicines sharing an
    ingredient. `excluded` lists medicines left out and why (age, stomach).
    """
    result = symptoms_mod.get_model().analyze(symptoms, top_k=top_k,
                                              have=medicines_you_have or [], age=age)
    urgent = result.get("urgent")
    if urgent:
        note = ("POSSIBLE EMERGENCY. Do not suggest any medicine. Tell the person, prominently: "
                + urgent["message"])
    elif result["abstained"]:
        note = {"out_of_scope": "Outside what MedScan covers. Suggest the person speak to a doctor or pharmacist.",
                "none_suitable": "The usual medicines for this aren't suitable here (see excluded). "
                                 "Suggest the person ask a pharmacist."}.get(
            result["reason"], "No confident match. Suggest the person describe it differently or ask a pharmacist.")
    else:
        note = ("Medicines commonly used for this condition, from MedScan's curated list. "
                "This is not a recommendation to take them.")
    return {"query": symptoms, "conditions": result["conditions"], "matches": result["matches"],
            "your_medicines": result["your_medicines"], "notes": result["notes"],
            "unmatched": result["unmatched"], "excluded": result["excluded"],
            "urgent": urgent, "note": note, "disclaimer": DISCLAIMER}


def _register_optional_tools() -> None:
    if os.environ.get("MEDSCAN_ENABLE_OCR", "1") != "0" and ocr_mod.is_available():
        mcp.add_tool(scan_medicine_image, title="Scan medicine photo (OCR)", annotations=ToolAnnotations(
            read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=True),
            structured_output=True)
    if os.environ.get("MEDSCAN_ENABLE_SYMPTOMS", "1") != "0":
        try:
            symptoms_mod.get_model()
        except FileNotFoundError:
            return
        mcp.add_tool(suggest_medicines_for_symptoms, title="Medicines commonly used for symptoms",
                     annotations=READ_ONLY, structured_output=True)


_register_optional_tools()


# --------------------------------------------------------------------------- HTTP routes

@mcp.custom_route("/health", methods=["GET"])
async def health(_: Request) -> JSONResponse:
    tools = [t.name for t in await mcp.list_tools()]
    return JSONResponse({"status": "ok", "service": "medscan-mcp", "version": __version__, "tools": tools})


@mcp.custom_route("/v1/tools", methods=["GET"])
async def rest_list_tools(_: Request) -> JSONResponse:
    tools = await mcp.list_tools()
    return JSONResponse({"tools": [
        {"name": t.name, "title": t.title, "description": t.description, "input_schema": t.input_schema}
        for t in tools
    ]})


@mcp.custom_route("/v1/tools/{name}", methods=["POST"])
async def rest_call_tool(request: Request) -> JSONResponse:
    name = request.path_params["name"]
    client = client_from_request(request)
    started = time.perf_counter()
    if int(request.headers.get("content-length") or 0) > MAX_BODY_BYTES:
        return JSONResponse({"error": "payload_too_large"}, status_code=413)
    known = {t.name for t in await mcp.list_tools()}
    if name not in known:
        return JSONResponse({"error": "unknown_tool", "tools": sorted(known)}, status_code=404)
    try:
        body = await request.body()
        args = json.loads(body) if body else {}
        if not isinstance(args, dict):
            raise ValueError
    except ValueError:
        return JSONResponse({"error": "bad_request", "message": "Body must be a JSON object of arguments."},
                            status_code=400)
    try:
        result = await mcp.call_tool(name, args)
    except UnexpectedToolError as exc:
        log_call(client, name, False, started, "rest", type(exc.__cause__ or exc).__name__)
        return JSONResponse({"error": "internal_error", "message": "The tool failed unexpectedly."},
                            status_code=500)
    except ToolError as exc:
        log_call(client, name, False, started, "rest", "ToolError")
        message = str(exc).removeprefix(f"Error executing tool {name}: ")
        return JSONResponse({"error": "invalid_request", "message": message}, status_code=400)
    log_call(client, name, True, started, "rest")
    payload = getattr(result, "structured_content", None)
    if isinstance(payload, dict) and set(payload) == {"result"}:
        payload = payload["result"]   # MCP wraps dict returns as {"result": ...}
    if payload is None:
        text = " ".join(getattr(c, "text", "") for c in (getattr(result, "content", None) or []))
        payload = {"result": text}
    return JSONResponse(payload)


# --------------------------------------------------------------------------- app

def _transport_security() -> TransportSecuritySettings:
    hosts = [h.strip() for h in os.environ.get("MEDSCAN_ALLOWED_HOSTS", "").split(",") if h.strip()]
    if hosts:
        return TransportSecuritySettings(enable_dns_rebinding_protection=True, allowed_hosts=hosts)
    # A public, key-protected API: no browser cookies to steal via DNS rebinding.
    return TransportSecuritySettings(enable_dns_rebinding_protection=False)


def create_app(keys: Optional[KeyStore] = None):
    keys = keys or KeyStore()
    if not keys.configured and not keys.allow_anonymous:
        print(json.dumps({"event": "warning", "message":
                          "No MEDSCAN_API_KEYS configured: every /mcp and /v1 request will get 401."}))
    starlette_app = mcp.streamable_http_app(
        stateless_http=True,       # no sessions: works behind Lambda / any load balancer
        json_response=True,        # plain JSON responses, no SSE streams
        max_request_body_size=MAX_BODY_BYTES,
        transport_security=_transport_security(),
    )
    return APIKeyMiddleware(starlette_app, keys)
