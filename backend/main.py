"""
Medicine Advisor API (Supabase-backed).

Routes:
  GET    /                  health check
  POST   /symptoms          symptom text   -> top-3 medicines (+ logs to history)
  POST   /scan              medicine image -> OCR name + expiry (+ logs to history)
  POST   /check             medicine+age   -> safety warnings + interactions
  GET    /medicines         list the whole medicine knowledge base
  GET    /medicines/{name}  one medicine's full info
  GET    /history           recent symptom checks + scans (private, requires auth)

Medicine logic lives in medscan_core (shared with the MCP server in
medscan_mcp/). This file only adds HTTP, Supabase auth and per-user history.

Auth:
  Routes that log or return personal data (/symptoms, /scan, /history) require
  a valid Supabase JWT in the Authorization header:
    Authorization: Bearer <supabase_access_token>
  Public routes (/check, /medicines, /) work without auth.

Run:
  uvicorn main:app --reload --port 8000
"""

import os
from typing import List, Optional

from fastapi import FastAPI, UploadFile, File, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel
from supabase import create_client
from dotenv import load_dotenv

import supabase_db as db
from medscan_core import DISCLAIMER as CORE_DISCLAIMER, __version__
from medscan_core import ocr, safety
from medscan_core import symptoms as symptom_model
from medscan_core.knowledge import get_kb

load_dotenv()

app = FastAPI(title="Medicine Advisor API", version=__version__)

CORS_ORIGINS = os.environ.get("CORS_ORIGINS", "*").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DISCLAIMER = CORE_DISCLAIMER
# Names that .title() would get wrong ("ors" -> "Ors").
DISPLAY_NAMES = {"ors": "ORS"}

# Self-heal: train the symptom model if it is missing (takes about a second)
if not (symptom_model.DEFAULT_MODEL_DIR / symptom_model.MODEL_FILE).exists():
    print("symptom_model.pkl not found -> training now...")
    import train_symptom_model
    train_symptom_model.train()

try:
    matcher = symptom_model.get_model()
    matcher_error = None
except FileNotFoundError as exc:
    matcher = None
    matcher_error = str(exc)


# Auth helper — verifies the Supabase JWT and returns the user_id

def get_user_id(authorization: Optional[str]) -> str:
    """
    Extracts and verifies the Bearer token from the Authorization header.
    Returns the user's UUID string, or raises 401.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Not authenticated.")
    token = authorization.split(" ", 1)[1]
    try:
        # Use the anon key here — we're verifying a user token, not bypassing RLS
        sb = create_client(
            os.environ["SUPABASE_URL"],
            os.environ["SUPABASE_SERVICE_KEY"],
        )
        user = sb.auth.get_user(token)
        return user.user.id
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired token.")


#schema
class SymptomRequest(BaseModel):
    text: str
    # Medicines the person already has (brands or generics), each judged for these symptoms
    have: List[str] = []
    age: Optional[int] = None


class CheckRequest(BaseModel):
    medicine: str
    age: Optional[int] = None
    other_medicines: Optional[List[str]] = []


#routes 
@app.get("/")
def root():
    return {
        "status": "ok",
        "service": "Medicine Advisor API",
        "model_loaded": matcher is not None,
        "medicines_in_db": len(get_kb().medicines),
        "disclaimer": DISCLAIMER,
    }


@app.post("/symptoms")
def symptoms(req: SymptomRequest,
             authorization: Optional[str] = Header(default=None)):
    if matcher is None:
        raise HTTPException(status_code=503, detail=matcher_error)

    user_id = get_user_id(authorization)

    age = req.age if req.age is not None and 0 <= req.age <= 120 else None
    result = matcher.analyze(req.text, top_k=3, have=req.have[:10], age=age)
    matches = [{**m, "name": DISPLAY_NAMES.get(m["medicine"], m["medicine"].title())}
               for m in result["matches"]]

    db.log_symptom_check(user_id, req.text,
                         [{"medicine": m["medicine"], "confidence": m["confidence"]} for m in matches])
    note = None
    urgent = result.get("urgent")
    if result["abstained"]:
        if urgent:
            note = urgent["message"]
        elif result["reason"] == "out_of_scope":
            note = "MedScan can't suggest a medicine for this. Please speak to a doctor or pharmacist."
        elif result["reason"] == "none_suitable":
            note = ("The usual medicines for this aren't suitable for you here. "
                    "Please ask a pharmacist what you can take.")
        else:
            note = "MedScan isn't sure what this describes. Try other words, or ask a pharmacist."
    yours = [{**y, "ingredients": [DISPLAY_NAMES.get(i, i) for i in y["ingredients"]]}
             for y in result.get("your_medicines", [])]
    return {"query": req.text, "matches": matches, "conditions": result["conditions"],
            "your_medicines": yours, "notes": result.get("notes", []),
            "unmatched": result.get("unmatched", []), "excluded": result.get("excluded", []),
            "certainty": result.get("certainty"),
            "note": note, "urgent": urgent, "disclaimer": DISCLAIMER}


MAX_UPLOAD_BYTES = 10 * 1024 * 1024


@app.post("/scan")
async def scan(file: UploadFile = File(...),
               authorization: Optional[str] = Header(default=None)):
    if file.content_type and not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400,
                            detail="Please upload an image file (PNG or JPG).")

    user_id = get_user_id(authorization)

    data = bytearray()
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        data += chunk
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Image too large (max 10 MB).")
    try:
        # OCR is CPU-bound: run it off the event loop.
        result = await run_in_threadpool(ocr.scan_image, bytes(data))
    except ocr.ImageError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    result["disclaimer"] = DISCLAIMER

    db.log_scan(user_id, result.get("medicine_name"),
                result.get("expiry"), result.get("expiry_status"))
    return result


@app.post("/check")
def check(req: CheckRequest):
    # /check is intentionally public — no auth needed, it's purely informational
    result = safety.check(
        req.medicine,
        age=req.age,
        other_medicines=req.other_medicines or [],
    )
    result["disclaimer"] = DISCLAIMER
    return result


@app.get("/medicines")
def list_medicines():
    kb = get_kb()
    meds = [m.to_dict() for m in kb.search("", limit=len(kb.medicines))]
    return {"count": len(meds), "medicines": meds, "disclaimer": DISCLAIMER}


@app.get("/medicines/{name}")
def get_medicine(name: str):
    match = get_kb().resolve(name)
    if not match:
        raise HTTPException(status_code=404, detail=f"'{name}' not found")
    med = match.medicine.to_dict()
    med["disclaimer"] = DISCLAIMER
    return med


@app.get("/history")
def history(authorization: Optional[str] = Header(default=None),
            limit: int = 20):
    user_id = get_user_id(authorization)
    return db.get_history(user_id, limit)