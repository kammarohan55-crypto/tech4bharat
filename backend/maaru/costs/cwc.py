"""Look up a published CWC bag tariff for a named Karnataka warehouse."""

from datetime import date, datetime
from math import isfinite
from zoneinfo import ZoneInfo

from maaru.config import get_assumption
from maaru.holdsell.units import price_per_quintal


def market_date() -> date:
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()


def warehouse_rates(crop: str, bag_kg: float, on: date) -> list[dict]:
    warehouses = get_assumption("storage.cwc_bag_tariff_fy2026_27").value["warehouses"]
    return [bag_tariff(name, crop, bag_kg, on) for name in warehouses]


def bag_tariff(warehouse: str, crop: str, bag_kg: float, on: date) -> dict:
    ref = get_assumption("storage.cwc_bag_tariff_fy2026_27")
    schedule = ref.value
    if not schedule["valid_from"] <= on.isoformat() <= schedule["valid_through"]:
        raise ValueError("Date is outside the published tariff period")
    names = {name.casefold(): name for name in schedule["warehouses"]}
    name = names.get(warehouse.strip().casefold())
    if name is None:
        raise ValueError(f"Supported CWC warehouses: {', '.join(names.values())}")
    crop = crop.strip().lower()
    bands = schedule["commodities"].get(crop)
    if bands is None:
        raise ValueError(f"Supported commodities: {', '.join(schedule['commodities'])}")
    if not isfinite(bag_kg) or not 0 < bag_kg <= bands[-1]["max_kg"]:
        raise ValueError(f"Bag weight must be positive and at most {bands[-1]['max_kg']} kg for {crop}")
    band = next(b for b in bands if bag_kg <= b["max_kg"])
    category = schedule["warehouses"][name]
    rupees = band["paise"][schedule["categories"].index(category)] / 100
    per_quintal = price_per_quintal(rupees, "bag", bag_kg)
    if not isfinite(per_quintal):
        raise ValueError("Bag weight is too small to convert to a rate per quintal")
    return {
        "operator": "Central Warehousing Corporation",
        "warehouse": name,
        "category": category,
        "crop": crop,
        "bag_kg": bag_kg,
        "inr_per_bag_month": rupees,
        "inr_per_quintal_month": round(per_quintal, 2),
        "basis": "Bag rate includes insurance, before rebates, applicable taxes and extra services",
        "valid_from": schedule["valid_from"],
        "valid_through": schedule["valid_through"],
        "source": ref.source,
    }
