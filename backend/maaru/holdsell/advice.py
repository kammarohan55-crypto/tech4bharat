"""Store-or-sell advice for one lot, shared by the API (/storage/advice) and the agent (storage node).

Reads the published weekly release (reports/storage/LATEST_RELEASE); it never fits a model. Money maths is
`decide` (deterministic). Farmer inputs are in their own units and converted by `units`. Unknown costs are
never filled in (golden rule 1, D76): rupee gains are withheld and HOLD/UNCERTAIN become NEEDS_COSTS (SELL_NOW
stands, because costs can only lower gains). Forecast quantiles are % changes of the state index, applied to
the farmer's offer (D77).
"""

from __future__ import annotations

import json
from datetime import date, timedelta

from maaru.holdsell import REPORTS
from maaru.holdsell import units as U
from maaru.holdsell.decide import Costs, decide


class NoRelease(LookupError):
    pass


def release() -> dict:
    latest = REPORTS / "LATEST_RELEASE"
    if not latest.exists():
        raise NoRelease("no store-or-sell release published yet")
    run = latest.read_text(encoding="utf-8").strip()
    return json.loads((REPORTS / run / "release.json").read_text(encoding="utf-8"))


def live_controls() -> dict:
    scores = max((REPORTS / "live").glob("????-??-??.scores.json"), default=None)
    return json.loads(scores.read_text("utf-8"))["slices"] if scores else {}


def outlook(crop: str) -> dict:
    from datetime import datetime

    from maaru.holdsell.public_context import IST, central_pool, events_for

    rel = release()
    c = rel["crops"].get(crop)
    if c is None:
        raise NoRelease(f"no outlook for {crop!r} in the current release")
    from maaru.holdsell.issue import FAMILY_OF, STRUCTURE

    order = ("price", "season", "msp", "rain", "water", "arrivals")
    used = {FAMILY_OF.get(f) for f in rel.get("features", []) if f not in STRUCTURE}
    # A manual issue can follow a weekly one. A tripped live switch still applies.
    controls = live_controls()
    slices = dict(c.get("slices", {}))
    for h in slices:
        if controls.get(f"{crop}/{h}", {}).get("disabled"):
            slices[h] = "research"
    events = events_for(crop, datetime.now(IST))
    guards = list(c.get("guards", []))
    if any(e["active_guard"] for e in events) and "policy_notification" not in guards:
        guards.append("policy_notification")
    return {
        "crop": crop,
        "issued_at": rel["issued_at"],
        "model_run": rel.get("model_run"),
        "lockbox_opened": rel.get("lockbox_opened", False),
        "families": [f for f in order if f in used],
        **c,
        "policy_events": events,
        "central_pool": central_pool(crop),
        "guards": guards,
        "slices": slices,
    }


def advise(
    out: dict,
    *,
    offer: float | None = None,
    offer_unit: U.Unit = "quintal",
    quantity: float | None = None,
    quantity_unit: U.Unit = "quintal",
    bag_kg: float | None = None,
    cash_need_days: int | None = None,
    commission_pct: float | None = None,
    rent: float | None = None,
    rent_unit: U.Unit = "quintal",
    rent_period: U.Period = "month",
    rent_months: float | None = None,
    loss_pct: float | None = None,
    loss_basis: str = "per_month",
    loss_months: float | None = None,
    interest_pct: float | None = None,
    interest_basis: str = "per_month",
    store_place: str | None = None,
    move_cost: float | None = None,
    move_unit: U.Unit = "quintal",
) -> dict:
    """`out` = outlook(crop). Raises ValueError for inputs that cannot be converted (bag without bag_kg)."""
    one_time = rent is not None and rent_period == "one_time"
    ref = U.price_per_quintal(offer, offer_unit, bag_kg) if offer is not None else out["base_price"]
    if one_time and not rent_months:
        raise ValueError("months stored is needed for a one-time storage charge")
    fixed = U.price_per_quintal(rent, rent_unit, bag_kg) if one_time else 0.0
    if rent is None:
        rent_m = None
    elif one_time:
        rent_m = 0.0
    else:
        rent_m = U.rent_per_quintal_month(rent, rent_unit, rent_period, rent_months, bag_kg)
    loss = U.loss_per_month(loss_pct, loss_basis, loss_months) if loss_pct is not None else None  # type: ignore[arg-type]
    intr = U.interest_per_month(interest_pct, interest_basis) if interest_pct is not None else None  # type: ignore[arg-type]
    qty_q = U.to_quintals(quantity, quantity_unit, bag_kg) if quantity is not None else None

    # D82: storing in a warehouse means an extra trip and loading/unloading that selling now does not; at home
    # there is no extra trip. Not stated -> unknown (gains withheld), never assumed to be zero.
    move_q = None
    if store_place == "home":
        move_q = 0.0
    elif store_place == "warehouse" and move_cost is not None:
        move_q = U.price_per_quintal(move_cost, move_unit, bag_kg)
    fixed += move_q or 0.0
    given = {"commission": commission_pct, "rent": rent_m, "loss": loss, "interest": intr}
    if store_place is None:
        given["store_place"] = None
    elif store_place == "warehouse":
        given["store_transport"] = move_q
    missing = [k for k, v in given.items() if v is None]
    costs = Costs(
        commission=(commission_pct or 0) / 100,
        loss_per_month=loss or 0.0,
        rent_per_month=rent_m or 0.0,
        interest_per_month=intr or 0.0,
        fixed_per_q=fixed,
        paid_months=rent_months if one_time else None,
        labels=tuple(f"{m} not given" for m in missing),
    )
    # The forecast is a % change of the Karnataka index. Applied to the farmer's own offer (their mandi, their
    # grade) it keeps that offer's gap to the index fixed, rather than comparing a mandi price with index
    # rupees.
    scale = ref / out["base_price"]
    keys = ("h", "days_to_window", "window_start", "window_end")
    windows = [
        {**{k: w[k] for k in keys if k in w}, **{q: w[q] * scale for q in ("p10", "p50", "p90")}}
        for w in out["windows"]
    ]
    enabled = {int(h): s == "enabled" for h, s in out.get("slices", {}).items()}
    from maaru.holdsell.storage_rules import storage_rules

    rule = storage_rules().get(out.get("crop"))
    issue = (
        (date.fromisoformat(out["base_week"]) + timedelta(days=7))
        if out.get("base_week")
        else date.fromisoformat(out["issued_at"][:10])
    )
    res = decide(
        ref,
        windows,
        costs,
        slice_enabled=enabled,
        cash_need_days=cash_need_days,
        guards=tuple(out.get("guards", [])),
        **(rule.limits(issue.month) if rule else {}),
    )
    if missing:
        if res["state"] in ("HOLD", "UNCERTAIN"):  # SELL_NOW holds (costs only lower gains); others stand
            res["state"] = "NEEDS_COSTS"
        res["chosen"] = None
        for w in res["windows"]:
            for k in ("gain_p10", "gain_p50", "gain_p90"):
                w[k] = None
            if set(missing) - {"rent"}:  # break-even rent is only meaningful when rent is the one unknown
                w["break_even_rent_p10"] = w["break_even_rent_p50"] = None
    elif qty_q:
        for w in res["windows"]:
            for k in ("gain_p10", "gain_p50", "gain_p90"):
                w[f"{k}_total"] = round(w[k] * qty_q, 0)
    return {
        "crop": out["crop"],
        "ref_price_per_q": round(ref, 2),
        "ref_source": "your offer" if offer is not None else "latest Karnataka index price",
        "price_basis": "forecast % change of the Karnataka index applied to this price",
        "quantity_q": qty_q,
        "rent_per_q_month": rent_m,
        "one_time_charge_per_q": fixed if one_time else None,
        "loss_per_month": loss,
        "interest_per_month": intr,
        "store_place": store_place,
        "move_cost_per_q": move_q,
        "missing_costs": missing,
        **res,
        "issued_at": out["issued_at"],
    }


def explain(adv: dict, lang: str = "en") -> str:
    """Template only (golden rule 5): every number is copied from `advise` output; the farmer decides."""
    st, ch = adv["state"], adv.get("chosen")
    if lang == "kn":
        if st == "HOLD" and ch:
            return (
                f"ಸಂಗ್ರಹಿಸಿ {ch.get('window_start', '')} ಸುಮಾರಿಗೆ ಮಾರಿದರೆ, ಕೆಟ್ಟ ಸಂದರ್ಭದಲ್ಲೂ "
                f"ಕ್ವಿಂಟಾಲ್‌ಗೆ ₹{round(ch['gain_p10'])} ಹೆಚ್ಚು ಸಿಗಬಹುದು (ಸಾಮಾನ್ಯವಾಗಿ ₹{round(ch['gain_p50'])}). "
                "ಅಂತಿಮ ನಿರ್ಧಾರ ನಿಮ್ಮದು."
            )
        if st == "SELL_NOW":
            return "ಸಂಗ್ರಹಿಸಿದರೆ ಸಾಮಾನ್ಯವಾಗಿ ನಷ್ಟ ಕಾಣುತ್ತದೆ; ಈಗ ಮಾರುವುದು ಸುರಕ್ಷಿತ. ಅಂತಿಮ ನಿರ್ಧಾರ ನಿಮ್ಮದು."
        if st == "NEEDS_COSTS":
            return "ನಿಮ್ಮ ಸಂಗ್ರಹ ವೆಚ್ಚ ತಿಳಿಸಿದರೆ ಲಾಭ ಲೆಕ್ಕ ಹಾಕುತ್ತೇವೆ. ಅಂತಿಮ ನಿರ್ಧಾರ ನಿಮ್ಮದು."
        return "ಸಂಗ್ರಹಿಸುವುದರಿಂದ ಲಾಭ ಖಚಿತವಲ್ಲ; ಬೆಲೆ ಏರಬಹುದು ಅಥವಾ ಇಳಿಯಬಹುದು. ಅಂತಿಮ ನಿರ್ಧಾರ ನಿಮ್ಮದು."
    if st == "HOLD" and ch:
        return (
            f"Storing and selling around {ch.get('window_start', 'the chosen window')} should pay even in a "
            "bad case: "
            f"₹{round(ch['gain_p10'])} more per quintal (typical ₹{round(ch['gain_p50'])}). You decide."
        )
    if st == "SELL_NOW":
        return "Storing loses money in the typical case; selling now is safer. You decide."
    if st == "NEEDS_COSTS":
        return "Tell us your storage costs and we will work out the gain. You decide."
    return "Storing may or may not pay: prices could go either way. You decide."
