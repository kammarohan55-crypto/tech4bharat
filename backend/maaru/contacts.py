"""Official phone numbers farmers can call (D83), from config/mandi_contacts.yaml (rules are there)."""

from __future__ import annotations

import re
from functools import lru_cache

import yaml

from maaru.config import REPO_ROOT

PATH = REPO_ROOT / "config" / "mandi_contacts.yaml"
REQUIRED = ("en", "kn", "phone", "display", "source", "source_en", "source_kn", "checked")


def market_key(name: str) -> str:
    """'Kolar APMC' / 'Kolar' / 'KOLAR' -> 'kolar'. The frontend uses the same rule (contacts.ts)."""
    return re.sub(r"[^a-z]", "", re.sub(r"\bapmc\b|\(f&v\)", "", name.lower()))


@lru_cache(maxsize=1)
def contacts() -> dict:
    d = yaml.safe_load(PATH.read_text(encoding="utf-8"))
    for e in [*d.get("helplines", []), *d.get("mandis", [])]:
        missing = [k for k in REQUIRED if not e.get(k)]
        if missing:
            raise ValueError(f"mandi_contacts.yaml entry {e.get('id') or e.get('market')} lacks {missing}")
        if not re.fullmatch(r"\d{10,11}", str(e["phone"])):
            raise ValueError(f"phone must be 10-11 digits, got {e['phone']!r}")
        if not str(e["source"]).startswith("https://"):
            raise ValueError("every number needs its official https source page")
    mandis = {market_key(m["market"]): {**m, "key": market_key(m["market"])} for m in d.get("mandis", [])}
    return {"checked": d["checked"], "helplines": d.get("helplines", []), "mandis": mandis,
            "lookup": d.get("lookup", {})}  # fmt: skip
