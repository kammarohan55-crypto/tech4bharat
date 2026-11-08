"""Current transport cost from real field quotes (field/transport_quotes.csv), replacing 2015-16 bands.

No official body publishes current farm-to-mandi transport rates for Karnataka, and online rate cards
are for Bengaluru city shifting (D61). So current cost comes only from quotes our team records from
drivers and farmers. Each quote is normalised to ₹ per crate as paid by the farmer, using the crop's
sourced crate weight. A distance band uses field quotes only when it has at least
`transport.field_quotes_min_per_band` of them; otherwise the caller keeps the labelled 2015-16 bands.
Nothing is interpolated between bands.
"""

from __future__ import annotations

import csv
import statistics
from pathlib import Path

from maaru.config import REPO_ROOT, get_assumption
from maaru.costs.units import crates_per_quintal

QUOTES_CSV = REPO_ROOT / "field" / "transport_quotes.csv"


def _per_crate(row: dict, crop: str) -> float | None:
    """₹ per crate from one quote, or None if the quote lacks what is needed (never guessed)."""
    try:
        amount = float(row["amount_inr"])
    except (KeyError, TypeError, ValueError):
        return None
    basis = (row.get("charge_basis") or "").strip().lower()
    cpq = crates_per_quintal(crop)
    if basis == "per_crate":
        return amount
    if basis == "per_quintal":
        return amount / cpq[0] if cpq else None
    if basis == "per_trip":
        try:
            cap = float(row["capacity_value"])
        except (KeyError, TypeError, ValueError):
            return None
        unit = (row.get("capacity_unit") or "").strip().lower()
        kg_per_q = float(get_assumption("units.kg_per_quintal").value)
        crates = {
            "crates": cap,
            "kg": cap / kg_per_q * cpq[0] if cpq else None,
            "quintal": cap * cpq[0] if cpq else None,
            "tonne": cap * float(get_assumption("units.kg_per_tonne").value) / kg_per_q * cpq[0]
            if cpq
            else None,
        }.get(unit)
        return amount / crates if crates else None
    return None


def band_quotes(
    band_max_km: float, band_min_km: float, crop: str = "Tomato", path: Path = QUOTES_CSV
) -> dict | None:
    """Median ₹/crate from quotes with reported road km in (band_min_km, band_max_km], else None."""
    if not path.exists():
        return None
    vals, dates = [], []
    with path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            try:
                km = float(row["road_km_reported"])
            except (KeyError, TypeError, ValueError):
                continue
            if not band_min_km < km <= band_max_km:
                continue
            v = _per_crate(row, crop)
            if v is not None and v > 0:
                vals.append(v)
                dates.append(row.get("quote_date") or "")
    need = int(get_assumption("transport.field_quotes_min_per_band").value)
    if len(vals) < need:
        return None
    ds = sorted(d for d in dates if d)
    span = f"{ds[0]} to {ds[-1]}" if ds else "undated"
    return {"median": round(statistics.median(vals), 2), "low": round(min(vals), 2),
            "high": round(max(vals), 2), "n": len(vals),
            "label": f"field transport quotes ({len(vals)} quotes, {span})"}  # fmt: skip
