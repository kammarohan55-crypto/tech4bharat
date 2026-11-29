"""Produce photo inspection for any crop (F16) with a prebuilt vision model (Gemini), no training.

Gemini's only job is golden-rule-5 style extraction: it fills a strict JSON form with what is *visible*
(produce, ripeness, defects, share affected, photo usable). It never gives prices, weights, shelf life or
advice. Deterministic code below maps the form to advice. The photo is resized and re-encoded (which drops
EXIF/location) before it leaves the server, sent only after the farmer consents, and never stored.
Measured reliability: reports/quality/<run>_vision/ (tomato vs hand labels; spot check on public photos).
"""

from __future__ import annotations

import base64
import json
from typing import Literal

import cv2
import numpy as np
import yaml
from pydantic import BaseModel

from maaru.config import REPO_ROOT, settings
from maaru.provider_keys import gemini_text, provider_post

_BASE = yaml.safe_load((REPO_ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))["gemini"][
    "base_url"
]

PRODUCE = [
    "tomato",
    "onion",
    "potato",
    "beans",
    "chilli",
    "brinjal",
    "cabbage",
    "cauliflower",
    "carrot",
    "okra",
    "capsicum",
    "cucumber",
    "banana",
    "mango",
    "other",
]
DEFECTS = [
    "rot",
    "mould",
    "sprouting",
    "greening",
    "bruising",
    "cracks",
    "shrivelling",
    "insect_damage",
    "soft_spots",
    "discolouration",
]
STORABLE = {"onion", "potato"}
SEVERE = {"rot", "mould", "insect_damage"}


class Inspection(BaseModel):
    photo_ok: bool
    is_produce: bool
    produce: Literal[tuple(PRODUCE)] | None = None  # type: ignore[valid-type]
    ripeness: Literal["unripe", "partly_ripe", "ripe", "overripe", "not_applicable"] = "not_applicable"
    defects: list[Literal[tuple(DEFECTS)]] = []  # type: ignore[valid-type]
    share_affected: Literal["none", "under_5_percent", "5_to_20_percent", "over_20_percent"] = "none"
    confidence: Literal["high", "medium", "low"] = "low"
    evidence_en: list[str] = []  # what the model SAW; phrases with digits are dropped (check.clean_evidence)
    evidence_kn: list[str] = []


SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "photo_ok": {"type": "BOOLEAN"},
        "is_produce": {"type": "BOOLEAN"},
        "produce": {"type": "STRING", "enum": PRODUCE, "nullable": True},
        "ripeness": {
            "type": "STRING",
            "enum": ["unripe", "partly_ripe", "ripe", "overripe", "not_applicable"],
        },
        "defects": {"type": "ARRAY", "items": {"type": "STRING", "enum": DEFECTS}},
        "share_affected": {
            "type": "STRING",
            "enum": ["none", "under_5_percent", "5_to_20_percent", "over_20_percent"],
        },
        "confidence": {"type": "STRING", "enum": ["high", "medium", "low"]},
        "evidence_en": {"type": "ARRAY", "items": {"type": "STRING"}, "maxItems": 3},
        "evidence_kn": {"type": "ARRAY", "items": {"type": "STRING"}, "maxItems": 3},
    },
    "required": ["photo_ok", "is_produce", "ripeness", "defects", "share_affected", "confidence"],
}

PROMPT = (
    "You inspect a photo of farm produce for a Karnataka farmer. Report ONLY what is visible, as the "
    "JSON object.\n"
    "photo_ok=false if the produce is not clearly visible (dark, blurred, too far). is_produce=false "
    "if no fruit or vegetable is shown. ripeness: for fruits like tomato/mango/banana judge colour "
    "(unripe=green, partly_ripe=colour turning, ripe=fully coloured, overripe=very "
    "soft/wrinkled/leaking); for onion, potato, beans and other vegetables use not_applicable. "
    "defects: list every visible defect, empty list if none. share_affected: rough share of the "
    "visible produce that shows any defect. evidence_en: up to three short English phrases naming what you "
    "SEE in this photo that supports your answers (for example 'dark soft patch near the stem', 'green "
    "shoots at the top'); evidence_kn: the same phrases in simple Kannada. Do NOT write any numbers. "
    "Do NOT give prices, weights, shelf life or advice."
)


class VisionError(RuntimeError):
    pass


def prepare(bgr: np.ndarray, max_side: int = 768) -> bytes:
    """Resize and re-encode as JPEG: smaller upload, and no EXIF (location) leaves the server."""
    s = max_side / max(bgr.shape[:2])
    if s < 1:
        bgr = cv2.resize(bgr, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        raise VisionError("could not encode photo")
    return buf.tobytes()


def _call(jpeg: bytes) -> str:
    s = settings()
    if not s.llm_model:
        raise VisionError("LLM_MODEL not set in .env")
    body = {
        "contents": [
            {
                "parts": [
                    {"text": PROMPT},
                    {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(jpeg).decode()}},
                ]
            }
        ],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseSchema": SCHEMA,
            "temperature": 0,
        },
    }
    url = f"{_BASE}/models/{s.llm_model}:generateContent"
    r = provider_post(s, "gemini", s.llm_model, url, VisionError, json=body, timeout=90)
    return gemini_text(r, VisionError)


def inspect(bgr: np.ndarray, call=None) -> Inspection:
    call = call or _call  # looked up at call time, so tests can replace the network call
    jpeg = prepare(bgr)
    try:  # temperature 0: a retry would return the same answer, so refuse instead
        return Inspection.model_validate(json.loads(call(jpeg)))
    except (ValueError, KeyError, IndexError) as exc:
        raise VisionError(f"vision output invalid: {type(exc).__name__}") from None


def advice(i: Inspection) -> dict:
    """Deterministic mapping from the visible-condition form to one advice code (no LLM text)."""
    if not i.photo_ok or not i.is_produce:
        return {"code": "retake", "why": "produce not clearly visible"}
    d = set(i.defects)
    if d & SEVERE:  # severity comes from the kind of defect, not from how much of the photo shows it (D67)
        return {
            "code": "sort_and_sell_now",
            "why": "rot, mould or pests seen: remove damaged pieces today, they spread",
        }
    if i.produce in STORABLE and d & {"sprouting", "greening"}:
        return {"code": "sell_soon_do_not_store", "why": "sprouting or greening seen: storage life is ending"}
    if (
        i.ripeness == "overripe"
        or d & {"soft_spots", "bruising", "cracks"}
        or i.share_affected in ("5_to_20_percent", "over_20_percent")
    ):
        return {
            "code": "sort_and_sell_soon",
            "why": "soft, bruised or cracked pieces seen: sort them out, sell soon",
        }
    if i.produce in STORABLE:
        return {"code": "good_can_store", "why": "no visible defects"}
    return {"code": "good", "why": "no visible defects"}
