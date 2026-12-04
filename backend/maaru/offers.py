"""Compare a farmer's trader quote with a completed mandi report or a second quoted price."""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from functools import lru_cache
from typing import Literal
from zoneinfo import ZoneInfo

import pandas as pd
import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from maaru.agent.compare import allowed_crops
from maaru.config import REPO_ROOT, get_assumption
from maaru.contacts import contacts, market_key

QuantityUnit = Literal["kg", "quintal", "bags", "crates"]
PriceUnit = Literal["kg", "quintal", "bag", "crate", "lot"]
Payment = Literal["today", "later", "unknown"]
RUPEE = Decimal("0.01")


def market_day() -> date:
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()


@lru_cache(maxsize=1)
def _price_source() -> str:
    cfg = yaml.safe_load((REPO_ROOT / "config/sources.yaml").read_text(encoding="utf-8"))
    return cfg["offers"]["price_source"]


def market_references(df: pd.DataFrame | None, crop: str, district: str | None, today: date) -> dict:
    if crop not in allowed_crops():
        raise ValueError("Choose a crop from the crop list")
    if df is None:
        return {"rows": [], "districts": []}
    # S3b is the dated history feed. Intraday S3 snapshots can be partial, even when viewed later.
    cols = ["district", "market", "variety", "grade", "date", "modal_price"]
    matching = df["commodity"].eq(crop) & df["source"].eq("S3b")
    if "unit" in df:
        matching &= df["unit"].eq("INR/quintal")
    rows = df.loc[matching, cols].dropna()
    rows = rows[
        rows["date"].lt(pd.Timestamp(today))
        & rows["modal_price"].between(0, float("inf"), inclusive="neither")
    ]
    keys = cols[:-2]
    for col in keys:
        rows[col] = rows[col].str.strip()
        rows = rows[rows[col].ne("")]
    districts = sorted(rows["district"].unique(), key=str.casefold)
    if district:
        rows = rows[rows["district"].str.casefold().eq(district.strip().casefold())]
    # Distinct, conflicting prices for one series on the same date cannot identify a single quote.
    rows = rows.drop_duplicates().drop_duplicates(keys + ["date"], keep=False)
    rows = rows.sort_values(["date", *keys], ascending=[False, True, True, True, True])
    newest = rows.drop_duplicates(keys, keep="first")
    max_age = get_assumption("live_prices.max_price_age_days_for_advice").value
    directory = contacts()["mandis"]
    refs = []
    for r in newest.itertuples(index=False):
        report_date = r.date.date()
        entry = {
            "market": r.market,
            "district": r.district,
            "variety": r.variety,
            "grade": r.grade,
            "date": report_date.isoformat(),
            "price_per_quintal": float(r.modal_price),
            "source": "S3b",
            "source_url": _price_source(),
        }
        identity = hashlib.sha256(json.dumps(entry, sort_keys=True).encode("utf-8")).hexdigest()
        contact = directory.get(market_key(r.market), {})
        refs.append(
            {
                **entry,
                "id": identity,
                "fresh": (today - report_date).days <= max_age,
                "market_kn": contact.get("kn"),
                "phone": contact.get("phone"),
            }
        )
    return {"rows": refs, "districts": districts}


class OfferIn(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    crop: str = Field(min_length=2, max_length=80)
    quantity: Decimal = Field(gt=0, le=100_000, decimal_places=3)
    unit: QuantityUnit
    # The UI uses this existing intake field for the weighed bag or crate.
    kg_per_bag: Decimal | None = Field(default=None, gt=0, le=200, decimal_places=3)
    trader_price: Decimal = Field(gt=0, le=1_000_000, decimal_places=2)
    price_unit: PriceUnit
    trader_deductions: Decimal = Field(ge=0, le=10_000_000, decimal_places=2)
    mandi_cost: Decimal | None = Field(default=None, ge=0, le=10_000_000, decimal_places=2)
    reference_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    mandi_price_per_quintal: Decimal | None = Field(default=None, gt=0, le=1_000_000, decimal_places=2)
    trader_payment: Payment = "unknown"
    mandi_payment: Payment = "unknown"
    district: str | None = Field(default=None, max_length=80)

    @field_validator("crop")
    @classmethod
    def validate_crop(cls, crop: str) -> str:
        if crop not in allowed_crops():
            raise ValueError("Choose a crop from the crop list")
        return crop

    @model_validator(mode="after")
    def compatible_units(self):
        if self.unit in ("bags", "crates") and self.kg_per_bag is None:
            raise ValueError("Enter the measured weight of one bag or crate")
        if self.price_unit == "bag" and self.unit != "bags":
            raise ValueError("Enter the quantity in bags for a price per bag")
        if self.price_unit == "crate" and self.unit != "crates":
            raise ValueError("Enter the quantity in crates for a price per crate")
        if self.reference_id and self.mandi_price_per_quintal is not None:
            raise ValueError("Choose a reported mandi price or enter one quote")
        return self


def _currency(amount: Decimal) -> float:
    return float(amount.quantize(RUPEE, rounding=ROUND_HALF_UP))


def compare_offer(offer: OfferIn, reference: dict | None) -> dict:
    kg_per_quintal = Decimal(str(get_assumption("units.kg_per_quintal").value))
    if offer.unit in ("bags", "crates"):
        assert offer.kg_per_bag is not None
        kg = offer.quantity * offer.kg_per_bag
    elif offer.unit == "kg":
        kg = offer.quantity
    else:
        kg = offer.quantity * kg_per_quintal
    quintals = kg / kg_per_quintal
    price_quantity = {
        "kg": kg,
        "quintal": quintals,
        "bag": offer.quantity,
        "crate": offer.quantity,
        "lot": Decimal(1),
    }[offer.price_unit]
    trader_gross = (price_quantity * offer.trader_price).quantize(RUPEE, rounding=ROUND_HALF_UP)
    trader_net = trader_gross - offer.trader_deductions

    rate = offer.mandi_price_per_quintal
    basis, reason = ("quoted", None) if rate is not None else ("none", "no_reference")
    if reference:
        basis = "reported"
        if reference["fresh"]:
            rate = Decimal(str(reference["price_per_quintal"]))
            reason = None
        else:
            reason = "stale_reference"
    mandi_gross = None if rate is None else (rate * quintals).quantize(RUPEE, rounding=ROUND_HALF_UP)
    mandi_net = difference = break_even = None
    if mandi_gross is not None:
        if offer.mandi_cost is None:
            reason = "missing_cost"
        else:
            mandi_net = mandi_gross - offer.mandi_cost
            difference = mandi_net - trader_net
            required = mandi_net + offer.trader_deductions
            if required > 0:
                # The trader's gross is rounded half up to the paise, including a halfway result.
                unrounded = (required - RUPEE / 2) / price_quantity
                break_even = float(unrounded.quantize(RUPEE, rounding=ROUND_CEILING))

    return {
        "trader_gross": _currency(trader_gross),
        "trader_net": _currency(trader_net),
        "weight_kg": float(kg),
        "mandi_gross": None if mandi_gross is None else _currency(mandi_gross),
        "mandi_net": None if mandi_net is None else _currency(mandi_net),
        "difference": None if difference is None else _currency(difference),
        "break_even_price": break_even,
        "break_even_unit": offer.price_unit,
        "reference": reference,
        "basis": basis,
        "reason": reason,
        "trader_payment": offer.trader_payment,
        "mandi_payment": offer.mandi_payment,
    }
