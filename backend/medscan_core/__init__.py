"""
MedScan core: the medicine logic with no web framework, database or network.

Used by both the web API (main.py) and the MCP server (medscan_mcp/).

    from medscan_core import safety, label, expiry, knowledge, symptoms, ocr
"""

__version__ = "3.0.0"

DISCLAIMER = (
    "Educational information, NOT medical advice. MedScan does not diagnose "
    "conditions or prescribe medicine. Always consult a qualified doctor or "
    "pharmacist before taking any medication."
)