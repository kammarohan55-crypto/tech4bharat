"""Slot extraction (golden rule 5): the LLM turns a farmer's words into a strict, validated JSON object.

It never computes, converts or invents prices or costs. Output is validated with Pydantic (bounded values,
enums); on invalid output we retry once, then return low confidence so the café operator takes over.
The read-back sentence is a code template, not LLM text.
"""

from __future__ import annotations

import json
from typing import Literal

import yaml
from pydantic import BaseModel, Field, ValidationError, field_validator

from maaru.config import REPO_ROOT, settings
from maaru.provider_keys import gemini_generate, gemini_text

_BASE = yaml.safe_load((REPO_ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))["gemini"][
    "base_url"
]
Unit = Literal["crates", "boxes", "bags", "quintals", "kg"]


def _crops() -> list[str]:
    """Every crop the farmer can compare in "where to sell" (main buttons + "More crops", D87), so voice is not
    limited to the four main crops (found 3 Dec 2026: "I have brinjal" was asked again)."""
    from maaru.agent.compare import allowed_crops

    return sorted(allowed_crops())


def _crop_kn() -> dict[str, str]:
    from maaru.agent.compare import sell_crops

    s = sell_crops()
    return {c["name"]: c["kn"] for c in [*s["main"], *(c for g in s["more"] for c in g["crops"])]}


class Slots(BaseModel):
    model_config = {"validate_assignment": True}

    crop: str | None = None
    quantity: float | None = Field(default=None, gt=0, le=100000)
    unit: Unit | None = None
    kg_per_bag: float | None = Field(default=None, gt=0, le=200)  # only when said ("50 kg each")
    village: str | None = Field(default=None, max_length=80)
    owes_trader: bool | None = None
    need_cash_within_days: int | None = Field(default=None, ge=0, le=365)
    confidence: Literal["high", "medium", "low"] = "low"

    @field_validator("crop")
    @classmethod
    def _known_crop(cls, v):
        if v is not None and v not in _crops():
            raise ValueError("not a crop in the where-to-sell list")
        return v


SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "crop": {"type": "STRING", "nullable": True, "enum": _crops()},
        "quantity": {"type": "NUMBER", "nullable": True},
        "unit": {"type": "STRING", "nullable": True, "enum": ["crates", "boxes", "bags", "quintals", "kg"]},
        "kg_per_bag": {"type": "NUMBER", "nullable": True},
        "village": {"type": "STRING", "nullable": True},
        "owes_trader": {"type": "BOOLEAN", "nullable": True},
        "need_cash_within_days": {"type": "INTEGER", "nullable": True},
        "confidence": {"type": "STRING", "enum": ["high", "medium", "low"]},
    },
    "required": ["confidence"],
}

PROMPT = (
    "You extract fields from what a Karnataka farmer said (Kannada or English). Return ONLY the JSON object.\n"
    "Rules: copy the crop, quantity, unit and village exactly as said; map the crop to one of the allowed values or null; "
    "do NOT guess missing fields (use null); do NOT compute or convert anything; do NOT output prices. "
    "kg_per_bag only if they say how much one bag weighs. "
    "owes_trader is true only if they say they owe a trader/commission agent. confidence = how sure you are overall.\n"
    "Farmer said: "
)


class SlotError(RuntimeError):
    pass


def _call(text: str) -> str:
    s = settings()
    body = {
        "contents": [{"parts": [{"text": PROMPT + text}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseSchema": SCHEMA,
            "temperature": 0,
        },
    }
    r = gemini_generate(s, body, SlotError, timeout=60)  # D86: fallback model when overloaded
    return gemini_text(r, SlotError)


def extract(text: str, call=_call) -> Slots:
    for _ in range(2):
        try:
            return Slots.model_validate(json.loads(call(text)))
        except (ValidationError, json.JSONDecodeError, KeyError, IndexError):
            continue
    return Slots(confidence="low")  # hand off to the café operator


def readback(s: Slots, lang: str = "kn") -> str:
    """Template read-back for confirmation; never LLM-written."""
    unit_kn = {"crates": "ಕ್ರೇಟ್", "boxes": "ಬಾಕ್ಸ್", "bags": "ಚೀಲ", "quintals": "ಕ್ವಿಂಟಾಲ್", "kg": "ಕೆಜಿ"}
    crop_kn = _crop_kn()
    if not s.crop or not s.quantity:
        return ("ದಯವಿಟ್ಟು ಬೆಳೆ, ಪ್ರಮಾಣ ಮತ್ತು ನಿಮ್ಮ ಊರನ್ನು ಹೇಳಿ." if lang == "kn"
                else "Please say your crop, how much, and your village.")  # fmt: skip
    q = f"{s.quantity:g}"
    bag_kn = f" ({s.kg_per_bag:g} ಕೆಜಿ ಚೀಲ)" if s.kg_per_bag else ""
    bag_en = f" ({s.kg_per_bag:g} kg each)" if s.kg_per_bag else ""
    if lang == "kn":
        return (f"ನೀವು ಹೇಳಿದ್ದು: {crop_kn.get(s.crop or '', s.crop or '?')}, {q} {unit_kn.get(s.unit or '', s.unit or '')}"
                f"{bag_kn}, ಊರು {s.village or '?'}. ಸರಿಯೇ?")  # fmt: skip
    return f"You said: {s.crop or '?'}, {q} {s.unit or ''}{bag_en}, village {s.village or '?'}. Is that right?"
