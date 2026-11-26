"""Farmer-entered storage costs in standard units -> per quintal per month (deterministic, F17 D72).

Units: quintal, kg, tonne, bag (bag weight in kg entered by the farmer; bags differ). Periods: per month,
per year, or one-time for the whole storage period (spread over the months stored). Loss: % per month or %
total for the period. Interest: % per month or % per year (simple, as the decision rule uses).
Conversion constants come from config/assumptions.yaml (units.kg_per_quintal, units.kg_per_tonne).
"""

from __future__ import annotations

from typing import Literal

from maaru.config import get_assumption

Unit = Literal["quintal", "kg", "tonne", "bag"]
Period = Literal["month", "year", "one_time"]


def kg_per(unit: Unit, bag_kg: float | None = None) -> float:
    if unit == "kg":
        return 1.0
    if unit == "quintal":
        return float(get_assumption("units.kg_per_quintal").value)
    if unit == "tonne":
        return float(get_assumption("units.kg_per_tonne").value)
    if unit == "bag":
        if not bag_kg or bag_kg <= 0:
            raise ValueError("bag weight (kg) is needed when the unit is 'bag'")
        return float(bag_kg)
    raise ValueError(f"unknown unit {unit!r}")


def price_per_quintal(amount: float, unit: Unit, bag_kg: float | None = None) -> float:
    """A price quoted per <unit> -> rupees per quintal."""
    return amount * kg_per("quintal") / kg_per(unit, bag_kg)


def to_quintals(qty: float, unit: Unit, bag_kg: float | None = None) -> float:
    return qty * kg_per(unit, bag_kg) / kg_per("quintal")


def rent_per_quintal_month(
    amount: float, unit: Unit, period: Period, months: float | None = None, bag_kg: float | None = None
) -> float:
    """Rent quoted per <unit> per <period> -> rupees per quintal per month."""
    per_q = price_per_quintal(amount, unit, bag_kg)
    if period == "month":
        return per_q
    if period == "year":
        return per_q / 12
    if period == "one_time":
        if not months or months <= 0:
            raise ValueError("months stored is needed to spread a one-time charge")
        return per_q / months
    raise ValueError(f"unknown period {period!r}")


def loss_per_month(
    value_pct: float, basis: Literal["per_month", "total"], months: float | None = None
) -> float:
    """Loss share per month; a total loss over `months` is converted to the equivalent monthly rate."""
    if basis == "per_month":
        return value_pct / 100
    if not months or months <= 0:
        raise ValueError("months stored is needed to convert a total loss")
    return 1 - (1 - value_pct / 100) ** (1 / months)


def interest_per_month(value_pct: float, basis: Literal["per_month", "per_year"]) -> float:
    return value_pct / 100 if basis == "per_month" else value_pct / 100 / 12
