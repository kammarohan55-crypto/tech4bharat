"""The one place where price units are converted (DATA_SOURCES §3.1).

Prices in data are ₹/quintal. Conversions use `units.kg_per_quintal` (and, for crates, the crop's
crate weight) from config/assumptions.yaml, never a number typed here.
"""

from __future__ import annotations

from maaru.config import get_assumption

CRATE_KG_ASSUMPTION = {"Tomato": "units.tomato_crate_kg"}  # crops with a sourced crate weight


def inr_per_kg(inr_per_quintal: float) -> float:
    return inr_per_quintal / float(get_assumption("units.kg_per_quintal").value)


def crates_per_quintal(crop: str) -> tuple[float, str | None] | None:
    """(crates per quintal, label) from the crop's sourced crate weight, or None if none is sourced."""
    path = CRATE_KG_ASSUMPTION.get(crop)
    if path is None:
        return None
    crate = get_assumption(path)
    return float(get_assumption("units.kg_per_quintal").value) / float(crate.value), crate.label


def inr_per_crate(inr_per_quintal: float, crop: str) -> tuple[float, str | None] | None:
    """(₹ per crate, label) or None if we have no sourced crate weight for this crop (never guessed).

    The label (e.g. "stale source (2015-16 ...)") must be shown wherever the ₹/crate value is shown."""
    path = CRATE_KG_ASSUMPTION.get(crop)
    if path is None:
        return None
    crate = get_assumption(path)
    return inr_per_kg(inr_per_quintal) * float(crate.value), crate.label


def to_tonnes(quantity: float, unit: str) -> float | None:
    """Arrival quantity -> tonnes. Known units only; anything else returns None (never guessed)."""
    u = str(unit).strip().lower()
    if u in {"tonnes", "tonne", "tons", "ton", "mt", "metric tonnes"}:
        return float(quantity)
    kg_t = float(get_assumption("units.kg_per_tonne").value)
    if u in {"quintal", "quintals", "qtl"}:
        return float(quantity) * float(get_assumption("units.kg_per_quintal").value) / kg_t
    if u in {"kg", "kgs", "kilogram", "kilograms"}:
        return float(quantity) / kg_t
    return None
