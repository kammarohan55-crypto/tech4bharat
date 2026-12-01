"""The Store tab in plain words (D88).

1. `plain_outlook`: one headline and three short points about where the price may go, built by code from
   the published weekly release only (forecast windows, past-years base rates, driver values, MSP, measured
   accuracy). Always the same order (what usually happens at this time of year, what is different now, so
   what we expect), so the points never contradict each other. Every number is copied from the release
   (golden rule 5); no LLM.
2. `simple_plan`: the farmer answers four things (how much, where it is kept, whose money, when cash is
   needed) and the deterministic storage maths (`advice.advise` -> `decide`) does the rest. Rent and interest
   come from sourced figures (CWC 2026-27 tariff; KCC 7% / 4% from PIB; warehouse-receipt loan 7% from
   NABARD) or the farmer's own number. A cost we cannot source is left out and named in the answer, never
   guessed (D82/D83).
"""

from __future__ import annotations

from datetime import date, timedelta

from maaru.config import assumptions
from maaru.holdsell import units as U

MONTH_KN = ["ಜನವರಿ", "ಫೆಬ್ರವರಿ", "ಮಾರ್ಚ್", "ಏಪ್ರಿಲ್", "ಮೇ", "ಜೂನ್", "ಜುಲೈ", "ಆಗಸ್ಟ್", "ಸೆಪ್ಟೆಂಬರ್", "ಅಕ್ಟೋಬರ್", "ನವೆಂಬರ್", "ಡಿಸೆಂಬರ್"]
MONTH_EN = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]
MAIN_H = 3  # the headline looks about three months ahead
GUARD_NOTE = {
    "out_of_range": (
        "ಈಗಿನ ಪರಿಸ್ಥಿತಿ ಹಿಂದಿನ ಹೆಚ್ಚಿನ ವರ್ಷಗಳಂತಿಲ್ಲ; ಆದ್ದರಿಂದ ಈ ವಾರ ಸಂಗ್ರಹಿಸಿ / ಮಾರಿ ಎಂಬ ಸಲಹೆ ಕೊಡುತ್ತಿಲ್ಲ.",
        "Today's situation is unlike most past years, so this week we give no store-or-sell call.",
    ),
    "policy_notification": (
        "ಈ ಬೆಳೆಯ ಬಗ್ಗೆ ಸರ್ಕಾರದ ಹೊಸ ಆದೇಶ ಬಂದಿದೆ (ವಿವರಗಳಲ್ಲಿ ನೋಡಿ); ದರ ಬದಲಾಗಬಹುದು, ಆದ್ದರಿಂದ ಈ ವಾರ ಸಲಹೆ ಕೊಡುತ್ತಿಲ್ಲ.",
        "A recent government order on this crop may move prices (see details), so this week we "
        "give no store-or-sell call.",
    ),
}

RESEARCH_EN = "forecast has not yet passed our own accuracy test: use it as a guide, not a promise."
RESEARCH_KN = "ದರ ಮುನ್ನೋಟ ಇನ್ನೂ ನಮ್ಮದೇ ನಿಖರತೆ ಪರೀಕ್ಷೆಯಲ್ಲಿ ಪಾಸಾಗಿಲ್ಲ: ಇದನ್ನು ಮಾರ್ಗದರ್ಶನವಾಗಿ ಮಾತ್ರ ಬಳಸಿ, ಖಚಿತ ಭರವಸೆಯಾಗಿ ಅಲ್ಲ."


def _inr(x: float) -> str:
    return f"₹{x:,.0f}"


def _month_idx(iso: str) -> int:
    """A sale window spans four weeks across a month boundary: name it by the month of its middle."""
    return (date.fromisoformat(iso[:10]) + timedelta(days=14)).month - 1


def _month(iso: str, lang: str, middle: bool = True) -> str:
    m = _month_idx(iso) if middle else date.fromisoformat(iso[:10]).month - 1
    return MONTH_KN[m] if lang == "kn" else MONTH_EN[m]


def _day(iso: str, lang: str) -> str:
    d = date.fromisoformat(iso[:10])
    return f"{d.day} {MONTH_KN[d.month - 1] if lang == 'kn' else MONTH_EN[d.month - 1][:3]}"


def _pct(x: float) -> str:
    return f"{abs(x):.0f}%"


def _signed(x: float) -> str:
    return f"{x:+.1f}%".replace("-", "−")


def _driver_point(d: dict, msp: dict | None, lang: str) -> str | None:
    """One sentence for a non-season driver from its values and direction; None when it carries no number."""
    v, up, kn = d.get("values") or {}, d.get("direction") == "up", lang == "kn"
    if up:
        after = (
            " ಹಿಂದಿನ ವರ್ಷಗಳಲ್ಲಿ ಹೀಗಿದ್ದಾಗ ನಂತರ ದರ ಹೆಚ್ಚು ಏರಿತ್ತು."
            if kn
            else " In past years, this usually meant a bigger rise later."
        )
    else:
        after = (
            " ಹಿಂದಿನ ವರ್ಷಗಳಲ್ಲಿ ಹೀಗಿದ್ದಾಗ ನಂತರ ದರ ಕಡಿಮೆ ಏರಿತ್ತು ಅಥವಾ ಇಳಿದಿತ್ತು."
            if kn
            else " In past years, this usually meant a smaller rise, or a fall, later."
        )

    def side(x: float) -> str:
        return ("ಹೆಚ್ಚು" if x > 0 else "ಕಡಿಮೆ") if kn else ("above" if x > 0 else "below")

    fam = d.get("family")
    if fam == "msp" and v.get("vs_msp_pct") is not None and msp:
        x = float(v["vs_msp_pct"])
        if kn:
            return f"ಇಂದಿನ ದರ ಸರ್ಕಾರದ ಬೆಂಬಲ ಬೆಲೆಗಿಂತ (MSP {_inr(msp['price'])}) {_pct(x)} {side(x)} ಇದೆ." + after
        return (
            f"Today's price is {_pct(x)} {side(x)} the government support price (MSP {_inr(msp['price'])})."
            + after
        )
    if fam == "price" and v.get("vs_52w_pct") is not None:
        x = float(v["vs_52w_pct"])
        if abs(x) < 0.5:
            return (
                "ದರ ಕಳೆದ ಒಂದು ವರ್ಷದ ಸಾಮಾನ್ಯ ಮಟ್ಟದಲ್ಲೇ ಇದೆ."
                if kn
                else "The price is at its usual level of the past year."
            ) + after
        if kn:
            return f"ದರ ಕಳೆದ ಒಂದು ವರ್ಷದ ಸಾಮಾನ್ಯ ಮಟ್ಟಕ್ಕಿಂತ {_pct(x)} {side(x)} ಇದೆ." + after
        return f"The price is {_pct(x)} {side(x)} its usual level of the past year." + after
    if fam == "rain" and v.get("sw_dep_pct") is not None:
        x = float(v["sw_dep_pct"])
        if kn:
            return f"ಈ ವರ್ಷದ ಮುಂಗಾರು ಮಳೆ ಹಿಂದಿನ 20 ವರ್ಷಗಳ ಸರಾಸರಿಗಿಂತ {_pct(x)} {side(x)} ಆಗಿತ್ತು." + after
        return (
            f"This year's monsoon rain was {_pct(x)} {side(x)} the average of the previous 20 years." + after
        )
    if fam == "water" and v.get("storage_pct") is not None:
        s, a = float(v["storage_pct"]), v.get("anomaly_pts")
        if kn:
            extra = (
                f" (ಈ ವಾರದ ಸಾಮಾನ್ಯಕ್ಕಿಂತ {abs(a):.0f} ಅಂಶ {side(a)})" if a is not None and abs(a) >= 0.5 else ""
            )
            return f"ಕರ್ನಾಟಕದ ಜಲಾಶಯಗಳಲ್ಲಿ {s:.0f}% ನೀರಿದೆ{extra}." + after
        extra = (
            f" ({abs(a):.0f} points {side(a)} usual for this week)" if a is not None and abs(a) >= 0.5 else ""
        )
        return f"Karnataka's reservoirs are {s:.0f}% full{extra}." + after
    if fam == "arrivals" and v.get("arrivals_4w_pct") is not None:
        x = float(v["arrivals_4w_pct"])
        if kn:
            return f"ಕಳೆದ 4 ವಾರಗಳಲ್ಲಿ ಮಂಡಿಗಳಿಗೆ ಬಂದ ಬೆಳೆ ಹಿಂದಿನ 5 ವರ್ಷಗಳಿಗಿಂತ {_pct(x)} {side(x)}." + after
        return (
            f"Arrivals at mandis in the last 4 weeks were {_pct(x)} {side(x)} the previous 5 years." + after
        )
    return None


def crop_label(out: dict, lang: str) -> str:
    if lang == "kn":
        return out.get("kn") or out["crop"]
    return str(out["crop"]).replace("_", " ")


def plain_outlook(out: dict, lang: str = "kn") -> dict:
    """`out` = advice.outlook(crop). Headline, three points, a trust line and notes, all from the release."""
    kn = lang == "kn"
    crop = crop_label(out, lang)
    wins = sorted(out["windows"], key=lambda w: w["h"])
    w = next((x for x in wins if x["h"] == MAIN_H), wins[len(wins) // 2])
    h, base = int(w["h"]), float(out["base_price"])
    month, base_month = _month(w["window_start"], lang), _month(out["base_week"], lang, middle=False)
    acc = (out.get("accuracy") or {}).get("by_h", {}).get(str(h))
    err = float(acc["typical_error_pct"]) if acc else None
    change = (w["p50"] / base - 1) * 100
    direction = "same" if err is not None and abs(change) < err else ("up" if change > 0 else "down")
    head_dir = {
        "same": ("ಸುಮಾರು ಇದೇ ದರ ಇರಬಹುದು", "likely about the same"),
        "up": ("ಹೆಚ್ಚಾಗಬಹುದು", "likely higher"),
        "down": ("ಕಡಿಮೆಯಾಗಬಹುದು", "likely lower"),
    }[direction]
    so_dir = {
        "same": ("ಈಗಿನಷ್ಟೇ", "about the same as now"),
        "up": ("ಈಗಿನದಕ್ಕಿಂತ ಹೆಚ್ಚು", "higher than now"),
        "down": ("ಈಗಿನದಕ್ಕಿಂತ ಕಡಿಮೆ", "lower than now"),
    }[direction]
    week = _day(out["base_week"], lang)
    lo, mid, hi = _inr(w["p10"]), _inr(w["p50"]), _inr(w["p90"])
    if kn:
        headline = (
            f"ಇತ್ತೀಚಿನ ಕರ್ನಾಟಕ ದರ ({week} ವಾರ): ಕ್ವಿಂಟಾಲ್‌ಗೆ {_inr(base)}. {month} ತಿಂಗಳಲ್ಲಿ: {head_dir[0]}, "
            f"{lo} ರಿಂದ {hi} ನಡುವೆ."
        )
    else:
        headline = (
            f"Latest Karnataka price: {_inr(base)} a quintal (week of {week}). In {month}: {head_dir[1]}, "
            f"between {lo} and {hi}."
        )
    points: list[str] = []
    ev = out.get("evidence") or {}
    br = (ev.get("base_rates") or {}).get(str(h))
    if br and br.get("years"):
        n, up, med = int(br["years"]), int(br["years_up"]), float(br["median_change_pct"])
        higher = up * 2 >= n
        k = up if higher else n - up
        span = f"{br['first_year']}–{br['last_year']}"
        if kn:
            word = "ಹೆಚ್ಚಿತ್ತು" if higher else "ಕಡಿಮೆ ಇತ್ತು"
            points.append(
                f"ಕಳೆದ {n} ವರ್ಷಗಳಲ್ಲಿ ({span}) {k} ವರ್ಷ {crop} ದರ {base_month} ತಿಂಗಳಿಗಿಂತ {month} "
                f"ತಿಂಗಳಲ್ಲಿ {word} (ಸಾಮಾನ್ಯವಾಗಿ {_signed(med)})."
            )
        else:
            word = "higher" if higher else "lower"
            points.append(
                f"In {k} of the last {n} years ({span}), {crop} was {word} in {month} than in {base_month} "
                f"(usually {_signed(med)})."
            )
    for d in ev.get("drivers") or []:  # the strongest non-season driver that carries a number
        if d.get("family") == "season":
            continue
        p = _driver_point(d, out.get("msp"), lang)
        if p:
            points.append(p)
            break
    if kn:
        points.append(f"ಆದ್ದರಿಂದ {month} ತಿಂಗಳಲ್ಲಿ ಸುಮಾರು {mid} ನಿರೀಕ್ಷೆ: {so_dir[0]}.")
    else:
        points.append(f"So we expect about {mid} in {month}: {so_dir[1]}.")
    trust = None
    if acc:
        span = f"{acc['first_year']}–{acc['last_year']}"
        if kn:
            trust = (
                f"ನಾವು ಎಷ್ಟು ಸರಿ ಇದ್ದೆವು: {h} ತಿಂಗಳು ಮುಂಚೆ ಹೇಳಿದ ದರದಲ್ಲಿ ಸಾಮಾನ್ಯವಾಗಿ ±{err:.0f}% ವ್ಯತ್ಯಾಸ ಇತ್ತು; "
                f"ಹೇಳಿದ ವ್ಯಾಪ್ತಿ 10 ರಲ್ಲಿ {acc['range_held_of_10']} ಸಲ ಸರಿಯಾಗಿತ್ತು ({span})."
            )
        else:
            trust = (
                f"How right we have been: {h} months ahead we were usually off by about ±{err:.0f}%, and the "
                f"range held {acc['range_held_of_10']} times in 10 ({span})."
            )
    enabled = (out.get("slices") or {}).get(str(h)) == "enabled"
    research = None
    if not enabled:
        if kn:
            research = f"{crop} {RESEARCH_KN}"
        else:
            research = f"Our {crop} {RESEARCH_EN}"
    guards = [GUARD_NOTE[g][0 if kn else 1] for g in out.get("guards") or [] if g in GUARD_NOTE]
    return {
        "crop": out["crop"],
        "h": h,
        "month": month,
        "headline": headline,
        "points": points,
        "trust": trust,
        "research_note": research,
        "guard_notes": guards,
        "base_week": out["base_week"],
        "base_price": base,
        "p10": w["p10"],
        "p50": w["p50"],
        "p90": w["p90"],
        "change_pct": round(change, 1),
        "typical_error_pct": err,
        "direction": direction,
        "cwc_commodity": CWC_COMMODITY.get(out["crop"]),
    }


# ---- simple plan -------------------------------------------------------------------------------------------

MONEY = {  # the farmer picks one; the rate is always the sourced figure, never a typed number (D88)
    "own": None,
    "kcc_on_time": ("credit.kcc_interest_annual_pct", "prompt_repayment_pct"),
    "kcc": ("credit.kcc_interest_annual_pct", "value"),
    "nwr": ("pledge_loan.interest_rate_annual_pct", "value"),
}
CASH_DAYS = {"month": 31, "three": 92, "six": 183}  # counted from today, not from the release date
CWC_COMMODITY = {"paddy": "paddy_non_basmati", "maize": "maize", "wheat": "wheat"}  # crops in the CWC tariff
# Where a sourced loss figure applies: the storage form it was measured in -> the farmer's place choices
LOSS_PLACES = {"ventilated_shed": {"home"}, "cold_store": {"private"}, "warehouse": {"cwc", "private"}}
PHYSICAL = {"cash_needed_sooner", "beyond_safe_storage", "not_storable_now", "beyond_paid_storage"}


def interest_for(money: str) -> tuple[float, str | None]:
    """(% per year, source URL) for the farmer's money choice."""
    spec = MONEY[money]
    if spec is None:
        return 0.0, None
    e = assumptions().entries[spec[0]]
    v = e.value if spec[1] == "value" else (e.model_extra or {}).get(spec[1])
    if v is None:
        raise ValueError(f"no sourced interest rate for {money}")
    return float(v), e.source


def money_options() -> dict:
    """The four money choices with their sourced yearly rate, source and year (shown on the buttons)."""
    out = {}
    for k, spec in MONEY.items():
        if spec is None:
            out[k] = {"pct_per_year": 0.0, "source": None, "year": None, "max_months": None}
            continue
        e = assumptions().entries[spec[0]]
        extra = e.model_extra or {}
        v = e.value if spec[1] == "value" else extra.get(spec[1])
        out[k] = {
            "pct_per_year": None if v is None else float(v),
            "source": e.source,
            "year": e.year,
            "max_months": extra.get("max_months"),
        }
    return out


def _loss_for(crop: str, place: str) -> tuple[float | None, dict | None]:
    """The crop's sourced storage loss (% per month) if it was measured in this kind of storage, else None."""
    from maaru.data.crops import storage_crops

    entry = next((c for c in storage_crops() if c["key"] == crop), {})
    e = assumptions().entries.get(entry.get("storage_loss") or "")
    if e is None or e.is_null:
        return None, None
    form = str((e.model_extra or {}).get("storage_form") or entry.get("storage_form") or "")
    if place not in LOSS_PLACES.get(form, set()):
        return None, None
    return float(e.value), {"pct_per_month": float(e.value), "source": e.source, "storage_form": form}


def _days_since_issue(out: dict) -> int:
    """Sale windows count days from the release's issue date (base week + 7 days, as `advise` uses); the
    farmer's cash deadline counts from today, so it is shifted by the days since the issue."""
    from maaru.costs.cwc import market_date

    issue = date.fromisoformat(out["base_week"]) + timedelta(days=7)
    return max(0, (market_date() - issue).days)


def simple_plan(out: dict, p: dict) -> dict:
    """`out` = advice.outlook(crop); `p` = the farmer's simple answers (api.PlanIn as a dict)."""
    from maaru.costs.cwc import bag_tariff, market_date
    from maaru.holdsell.advice import advise

    unit, bag_kg, place = p["unit"], p.get("bag_kg"), p["place"]
    qty_q = U.to_quintals(p["quantity"], unit, bag_kg)
    if qty_q <= 0:
        raise ValueError("quantity must be more than zero")
    if p["money"] == "nwr" and place == "home":
        raise ValueError("a warehouse-receipt loan needs the produce in a registered warehouse")
    excluded: list[str] = []
    used: dict = {}
    # where it is kept -> rent per quintal per month
    if place == "home":
        rent, store_place = 0.0, "home"
    elif place == "cwc":
        commodity = CWC_COMMODITY.get(out["crop"])
        if commodity is None:
            raise ValueError(
                "no published CWC rate for this crop; choose a private warehouse and enter its rent"
            )
        if not bag_kg or not p.get("warehouse"):
            raise ValueError("the CWC rate needs the bag weight and the warehouse")
        t = bag_tariff(p["warehouse"], commodity, bag_kg, market_date())
        rent, store_place = float(t["inr_per_quintal_month"]), "warehouse"
        used["rent"] = {
            "inr_per_quintal_month": rent,
            "warehouse": t["warehouse"],
            "inr_per_bag_month": t["inr_per_bag_month"],
            "source": t["source"],
            "valid_through": t["valid_through"],
        }
    else:
        if p.get("rent") is None:
            raise ValueError("a private warehouse or cold store needs its rent")
        rent = U.price_per_quintal(float(p["rent"]), p.get("rent_unit") or "quintal", bag_kg)
        store_place = "warehouse"
        used["rent"] = {"inr_per_quintal_month": round(rent, 2), "source": None}
    # the extra trip to the warehouse and back: the farmer's own total, else left out and named
    trip_q = 0.0
    if store_place == "warehouse":
        if p.get("trip") is None:
            excluded.append("trip")
        else:
            trip_q = float(p["trip"]) / qty_q
    rate, rate_src = interest_for(p["money"])
    used["interest"] = {"pct_per_year": rate, "source": rate_src, "choice": p["money"]}
    # storage loss: the farmer's own figure, else the sourced figure for this storage, else left out and named
    loss = p.get("loss_pct")
    if loss is None:
        loss, cite = _loss_for(out["crop"], place)
        if loss is None:
            loss = 0.0
            excluded.append("loss")
        else:
            used["loss"] = cite
    else:
        used["loss"] = {"pct_per_month": float(loss), "source": None}
    excluded.append("sale_costs")  # commission, hamali and transport at sale: about the same now or later
    adv = advise(
        out,
        offer=p.get("offer"),
        offer_unit="quintal",
        quantity=qty_q,
        quantity_unit="quintal",
        cash_need_days=CASH_DAYS[p["cash"]] + _days_since_issue(out),
        commission_pct=0.0,
        rent=rent,
        rent_unit="quintal",
        rent_period="month",
        loss_pct=float(loss),
        loss_basis="per_month",
        interest_pct=rate,
        interest_basis="per_year",
        store_place=store_place,
        move_cost=trip_q,
        move_unit="quintal",
    )
    price = float(adv["ref_price_per_q"])
    sell_now = round(price * qty_q)
    guards = set(out.get("guards") or [])
    months = []
    for w in adv["windows"]:
        blocked = [b for b in w["blocked"] if b in PHYSICAL]
        g10, g50 = w["gain_p10"] * qty_q, w["gain_p50"] * qty_q
        months.append(
            {
                "h": w["h"],
                "month_en": _month(w["window_start"], "en"),
                "month_kn": _month(w["window_start"], "kn"),
                "window_start": w["window_start"],
                "blocked": blocked,
                "research": "slice_not_enabled" in w["blocked"],
                "withheld": bool(guards & set(w["blocked"])),
                "price_typical": round(w["p50"]),
                "price_bad": round(w["p10"]),
                "stored_total_typical": round(sell_now + g50),
                "stored_total_bad": round(sell_now + g10),
                "gain_total_typical": round(g50),
                "gain_total_bad": round(g10),
                "break_even_rent": round(w["break_even_rent_p50"], 2),
                "interest_total": round(sell_now * rate / 100 * w["h"] / 12),
            }
        )
    allowed = [m for m in months if not m["blocked"]]
    main = (
        next((m for m in allowed if m["h"] == MAIN_H), None)
        or max((m for m in allowed if m["h"] < MAIN_H), key=lambda m: m["h"], default=None)
        or min(allowed, key=lambda m: m["h"], default=None)
    )
    if guards:
        verdict = "withheld"
    elif main is None:
        why = {b for m in months for b in m["blocked"]}
        verdict = "cash_sooner" if why == {"cash_needed_sooner"} else "cannot_store"
    elif main["gain_total_bad"] > 0:
        verdict = "pays_even_bad"
    elif main["gain_total_typical"] > 0:
        verdict = "pays_typical"
    else:
        verdict = "does_not_pay"
    return {
        "crop": out["crop"],
        "quantity_q": round(qty_q, 3),
        "price_per_q": price,
        "price_source": "offer" if p.get("offer") is not None else "karnataka_index",
        "base_week": out["base_week"],
        "sell_now_total": sell_now,
        "months": months,
        "main_h": main and main["h"],
        "verdict": verdict,
        "excluded": excluded,
        "used": used,
        "rent_per_q_month": round(rent, 2),
        "trip_per_q": round(trip_q, 2),
        "interest_pct_per_year": rate,
        "issued_at": out["issued_at"],
    }
