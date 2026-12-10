"""
OCR for photos of medicine strips and boxes (EasyOCR).

EasyOCR pulls in PyTorch, so it is optional: everything else in medscan_core
works without it, and `is_available()` reports whether it is installed.

Environment:
  MEDSCAN_EASYOCR_DIR   folder holding pre-downloaded EasyOCR models. When
                        set, nothing is downloaded at runtime (needed on AWS
                        Lambda, where only /tmp is writable).
"""

from __future__ import annotations

import importlib.util
import io
import os
import re
import tempfile
import threading
from datetime import date
from typing import List, Optional, Tuple

from .label import analyze_label_text

MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_SIDE_PX = 2000          # larger photos are downscaled before OCR
MAX_PIXELS = 50_000_000     # refuse decompression bombs

_reader = None
_reader_lock = threading.Lock()


class ImageError(ValueError):
    """The upload is not a usable image."""


def is_available() -> bool:
    return importlib.util.find_spec("easyocr") is not None


def _get_reader():
    global _reader
    with _reader_lock:
        if _reader is None:
            import easyocr
            model_dir = os.environ.get("MEDSCAN_EASYOCR_DIR")
            kwargs = {"gpu": False, "verbose": False}
            if model_dir:
                kwargs.update(model_storage_directory=model_dir,
                              user_network_directory=os.path.join(model_dir, "user_network"),
                              download_enabled=False)
            _reader = easyocr.Reader(["en"], **kwargs)
    return _reader


def _prepare(data: bytes) -> str:
    """Validate the bytes are an image, downscale, write a temp PNG."""
    if not data:
        raise ImageError("Empty image.")
    if len(data) > MAX_IMAGE_BYTES:
        raise ImageError("Image too large (max 10 MB).")
    from PIL import Image, UnidentifiedImageError
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ImageError("Could not read the image. Send a PNG or JPEG photo.") from exc
    img = img.convert("RGB")
    img.thumbnail((MAX_SIDE_PX, MAX_SIDE_PX))
    fd, path = tempfile.mkstemp(suffix=".png")
    with os.fdopen(fd, "wb") as fh:
        img.save(fh, format="PNG")
    return path


def read_text(data: bytes) -> Tuple[List[str], Optional[str]]:
    """OCR an image. Returns (text lines, tallest text block)."""
    path = _prepare(data)
    try:
        results = _get_reader().readtext(path)
    finally:
        os.unlink(path)
    lines: List[str] = []
    tallest, tallest_h = None, 0.0
    for bbox, text, _conf in results:
        text = (text or "").strip()
        if not text:
            continue
        lines.append(text)
        ys = [p[1] for p in bbox]
        height = max(ys) - min(ys)
        if len(re.sub(r"[^A-Za-z]", "", text)) >= 3 and height > tallest_h:
            tallest, tallest_h = text, height
    return lines, tallest


def scan_image(data: bytes, reference_date: Optional[date] = None) -> dict:
    """OCR a photo, then identify the medicine and expiry from the text.

    The tallest text block (usually the brand, printed largest) is returned
    as `label_name`. When the medicine isn't in the main knowledge base it is
    also the best name to show ("Sibelium 10 mg", containing flunarizine).
    If nothing at all is identified, match_method is "ocr_fallback".
    """
    lines, tallest = read_text(data)
    raw = "\n".join(lines)
    result = analyze_label_text(raw, reference_date)
    result["raw_text"] = raw
    result["label_name"] = tallest
    if not result["identified"] and tallest:
        result["medicine_name"] = tallest
        result["match_method"] = "ocr_fallback"
    return result