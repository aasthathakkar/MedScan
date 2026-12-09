"""
Expiry-date parsing for medicine labels.

Strips usually print both a manufacturing and an expiry date
("MFG. JAN 2024  EXP. DEC 2026"). Each date found is tagged by the nearest
keyword before it (EXP / MFG / MRP), and the expiry is chosen in this order:

  1. a date tagged EXP / Expiry / Use before / Best before
  2. otherwise the latest date that is not tagged MFG or MRP

Years outside 2015-2040 are rejected as OCR misreads ("7022").
A medicine is good until the last day of its expiry month.
"""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional

IST = timezone(timedelta(hours=5, minutes=30))
EXPIRING_SOON_DAYS = 90
_MIN_YEAR, _MAX_YEAR = 2015, 2040
_LOOKBACK = 24

_MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_abbr) if m}
_MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_name) if m})
_MONTHS["sept"] = 9

_MONTH_NAME_RE = re.compile(
    r"(?<![a-z])(" + "|".join(sorted(_MONTHS, key=len, reverse=True)) + r")\s*[/\-.,' ]?\s*(\d{4}|\d{2})(?!\d)")
_NUMERIC_RES = [
    ("my", re.compile(r"(?<!\d)(\d{1,2})\s*[/\-.]\s*(\d{4})(?!\d)")),   # 12/2026, 05-2027
    ("ym", re.compile(r"(?<!\d)(\d{4})\s*[/\-.]\s*(\d{1,2})(?!\d)")),   # 2026/12
    ("my", re.compile(r"(?<!\d)(\d{1,2})\s*[/\-.]\s*(\d{2})(?![\d/\-.])")),  # 12/26
]

_EXP_KEY = re.compile(r"(exp(?:iry|iration)?|use\s*before|use\s*by|best\s*before|valid\s*(?:till|until))", re.I)
_MFG_KEY = re.compile(r"(mfg|mfd|manufactured|manufacturing|mfg\.?\s*date|date\s*of\s*mfg)", re.I)
_PRICE_KEY = re.compile(r"(m\.?\s*r\.?\s*p|rs\.?|inr|₹|price)", re.I)


@dataclass(frozen=True)
class _Candidate:
    month: int
    year: int
    pos: int
    tag: str  # "exp" | "mfg" | "price" | ""


def today_ist() -> date:
    return datetime.now(IST).date()


def _tag_for(text: str, pos: int) -> str:
    window = text[max(0, pos - _LOOKBACK):pos]
    best, best_at = "", -1
    for tag, rx in (("exp", _EXP_KEY), ("mfg", _MFG_KEY), ("price", _PRICE_KEY)):
        for m in rx.finditer(window):
            if m.end() > best_at:
                best, best_at = tag, m.end()
    return best


def _candidates(text: str) -> List[_Candidate]:
    t = text.lower()
    out: List[_Candidate] = []
    taken: List[range] = []

    def add(month: int, year: int, start: int, end: int) -> None:
        if year < 100:
            year += 2000
        if not (_MIN_YEAR <= year <= _MAX_YEAR) or not (1 <= month <= 12):
            return
        if any(start in r or (end - 1) in r for r in taken):
            return
        taken.append(range(start, end))
        out.append(_Candidate(month, year, start, _tag_for(t, start)))

    for m in _MONTH_NAME_RE.finditer(t):
        add(_MONTHS[m.group(1)], int(m.group(2)), m.start(), m.end())
    for order, rx in _NUMERIC_RES:
        for m in rx.finditer(t):
            a, b = int(m.group(1)), int(m.group(2))
            month, year = (a, b) if order == "my" else (b, a)
            add(month, year, m.start(), m.end())
    return sorted(out, key=lambda c: c.pos)


def _status(month: int, year: int, ref: date) -> dict:
    expiry_end = date(year, month, calendar.monthrange(year, month)[1])
    days = (expiry_end - ref).days
    if days < 0:
        status = "expired"
    elif days <= EXPIRING_SOON_DAYS:
        status = "expiring_soon"
    else:
        status = "valid"
    return {"expiry_status": status, "days_until_expiry": days, "expiry_iso": expiry_end.isoformat()}


def parse_expiry(text: str, reference_date: Optional[date] = None) -> dict:
    """Find the expiry date in label text and say whether it has passed.

    Returns expiry ("MM/YYYY" or None), expiry_iso (last day of that month),
    expiry_status ("expired" | "expiring_soon" | "valid" | "unknown"),
    days_until_expiry, expiry_source ("labelled" | "inferred" | None),
    manufactured ("MM/YYYY" or None) and as_of (the date compared against).
    """
    ref = reference_date or today_ist()
    cands = _candidates(text or "")
    labelled = [c for c in cands if c.tag == "exp"]
    mfg = [c for c in cands if c.tag == "mfg"]
    chosen, source = None, None
    if labelled:
        chosen, source = labelled[0], "labelled"
    else:
        untagged = [c for c in cands if c.tag == ""]
        if untagged:
            chosen, source = max(untagged, key=lambda c: (c.year, c.month)), "inferred"

    result = {
        "expiry": None, "expiry_iso": None, "expiry_status": "unknown",
        "days_until_expiry": None, "expiry_source": None,
        "manufactured": f"{mfg[0].month:02d}/{mfg[0].year}" if mfg else None,
        "as_of": ref.isoformat(),
    }
    if chosen:
        result.update(_status(chosen.month, chosen.year, ref))
        result["expiry"] = f"{chosen.month:02d}/{chosen.year}"
        result["expiry_source"] = source
    return result