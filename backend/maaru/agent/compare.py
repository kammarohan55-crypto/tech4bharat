"""Where to sell today, kept simple for the farmer (D86).

Today's real mandi prices from two official sources, road distance from the farmer's village (OSRM, cached),
and the farmer's quantity:
* data.gov.in (Agmarknet live board, S3/S3b) and Krishi Marata Vahini (Karnataka's APMC board, S21, D89).
  Within each source one variety and grade is compared like for like (D42/D60); per mandi the fresher of the two
  reports is used (a tie goes to KMV, where the APMCs report first), and the card shows both, each with its date.

* "In your hand" = modal price x quantity, minus the ONE optional total the farmer enters for this trip
  (vehicle, loading, crate hire, commission...). Nothing is assumed or filled in (D82/D83).
* Every mandi within the policy distance with a price no older than the advice limit
  (`live_prices.max_price_age_days_for_advice`) is compared. Mandis without a regular reporting record (D32)
  are flagged "irregular" for the farmer to confirm by phone, not dropped: a real price from today beats none.
* Distance matters through the trip, so each option shows the published mini-truck estimate for its
  distance (D85, a hint only) and the advice says how much more the trip to the best mandi may cost than the
  trip to the nearest one before going there stops paying.
* With no fresh price, nothing is recommended: the latest price and its date are shown per nearby mandi.
Nothing is stored: this is a read-only calculation.
"""

from __future__ import annotations

from collections import Counter

import yaml

from maaru.config import REPO_ROOT, AssumptionMissing, get_assumption

CROPS = ("Tomato", "Onion", "Potato", "Beans")  # main buttons: config/crops.yaml advisory crops


def sell_crops() -> dict:
    """Main crops (buttons) and "More crops" (config/sell_crops.yaml, D87), with Kannada names."""
    from maaru.data.crops import load_crops

    main = [{"name": c["name"], "kn": c["kn"]} for c in load_crops()["advisory_crops"] if c["name"] in CROPS]
    cfg = yaml.safe_load((REPO_ROOT / "config" / "sell_crops.yaml").read_text(encoding="utf-8"))["groups"]
    more = [
        {"group": g, "crops": [{"name": c["name"], "kn": c["kn"]} for c in items]} for g, items in cfg.items()
    ]
    return {"main": main, "more": more}


def allowed_crops() -> set[str]:
    s = sell_crops()
    return {c["name"] for c in s["main"]} | {c["name"] for g in s["more"] for c in g["crops"]}


UNITS = ("crates", "bags", "quintal", "kg")


def quantity_quintals(crop: str, quantity: float, unit: str, kg_per_bag: float | None = None) -> float:
    """The farmer's quantity in quintals. Crates only where a crate weight is sourced (tomato); bags need the
    farmer's own kg per bag (never assumed)."""
    if quantity <= 0:
        raise ValueError("quantity must be > 0")
    kg_q = float(get_assumption("units.kg_per_quintal").value)
    if unit == "quintal":
        return float(quantity)
    if unit == "kg":
        return quantity / kg_q
    if unit == "bags":
        if not kg_per_bag or kg_per_bag <= 0:
            raise ValueError("bags need kg_per_bag")
        return quantity * kg_per_bag / kg_q
    if unit == "crates":
        from maaru.costs.units import crates_per_quintal

        cpq = crates_per_quintal(crop)
        if not cpq:
            raise ValueError(f"no sourced crate weight for {crop}: use bags, quintal or kg")
        return quantity / cpq[0]
    raise ValueError(f"unknown unit {unit!r}")


def _key(name: str, aliases: dict[str, str] | None = None) -> str:
    from maaru.agent.options import canonical

    return canonical(name, aliases or {})


def _like_for_like(rows: list[dict], near: set[str], max_age: int, aliases: dict[str, str] | None):
    """Within ONE source: the most common (variety, grade) among fresh rows at nearby mandis, and the newest
    such row per mandi key."""
    fresh = [r for r in rows if r["days_old"] <= max_age]
    vg = Counter((r["variety"], r["grade"]) for r in fresh if _key(r["market"], aliases) in near)
    variety, grade = vg.most_common(1)[0][0] if vg else (None, None)
    newest: dict[str, dict] = {}
    for r in sorted(fresh, key=lambda r: r["days_old"]):
        if (r["variety"], r["grade"]) == (variety, grade):
            newest.setdefault(_key(r["market"], aliases), r)
    return variety, grade, newest


def _side(r: dict | None) -> dict | None:
    if r is None:
        return None
    return {"modal_price": r["modal_price"], "price_date": r["date"], "days_old": r["days_old"],
            "variety": r["variety"], "grade": r["grade"], "arrivals_q": r.get("arrivals_q")}  # fmt: skip


def _fresher(govt: dict | None, kmv: dict | None) -> dict | None:
    """The newer report; on the same day KMV, where the APMCs report first (D89)."""
    if kmv is not None and (govt is None or kmv["days_old"] <= govt["days_old"]):
        return kmv
    return govt


def rank(
    rows: list[dict],
    dist: dict[str, float],
    eligible: set[str] | None,
    mandis: list[str],
    quantity_q: float,
    extra_cost: float | None,
    max_km: float,
    max_age: int,
    aliases: dict[str, str] | None = None,
    names_kn: dict[str, str] | None = None,
    kmv_rows: list[dict] | None = None,
) -> dict:
    """Pure ranking (tested): board rows (+ KMV rows) + road km per mandi -> options, nearest, break-even, or
    latest prices. `aliases` (feed-name key -> config market) lets renamed feeds match (D86, D89)."""
    names_kn = names_kn or {}
    from maaru.geo.route import hire_estimate

    near = [m for m in mandis if dist.get(m) is not None and dist[m] <= max_km]
    near_keys = {_key(m) for m in near}
    variety, grade, govt_new = _like_for_like(rows, near_keys, max_age, aliases)
    k_variety, k_grade, kmv_new = _like_for_like(kmv_rows or [], near_keys, max_age, aliases)
    opts, skipped = [], []
    for m in sorted(near, key=lambda m: dist[m]):
        g, k = govt_new.get(_key(m)), kmv_new.get(_key(m))
        r = _fresher(g, k)
        if r is None:
            skipped.append({"mandi": m, "road_km": dist[m], "reason": "no_fresh_price"})
            continue
        gross = round(r["modal_price"] * quantity_q)
        h = hire_estimate(dist[m])
        opts.append({
            "mandi": m, "mandi_kn": names_kn.get(m), "live_market_name": r["market"], "road_km": dist[m],
            "price_date": r["date"],
            "days_old": r["days_old"], "modal_price": r["modal_price"], "gross_total": gross,
            "in_hand_total": None if extra_cost is None else round(gross - extra_cost),
            # D86: a fresh real price counts even where reporting is irregular (D32 is for the backtest);
            # the farmer sees the flag and a call button to confirm before going
            "irregular": None if eligible is None else m not in eligible,  # None: no reporting record
            "hire_low": h["per_trip_low"], "hire_high": h["per_trip_high"], "source": r.get("source"),
            "variety": r["variety"], "grade": r["grade"], "arrivals_q": r.get("arrivals_q"),
            "govt": _side(g), "kmv": _side(k),
        })  # fmt: skip
    opts.sort(key=lambda o: (-o["gross_total"], o["road_km"]))  # same costs everywhere -> rank by gross
    nearest = min(opts, key=lambda o: o["road_km"]) if opts else None
    best = opts[0] if opts else None
    break_even = None
    if best and nearest and best is not nearest:
        break_even = (
            best["gross_total"] - nearest["gross_total"]
        )  # extra trip cost (Rs, whole load) to stay ahead
    latest = []
    if not opts:  # nothing fresh: show what is known, dated, with no recommendation
        last: dict[str, dict] = {}
        both = [*(kmv_rows or []), *rows]  # KMV first, so a same-day tie keeps KMV
        for r in sorted(both, key=lambda r: r["days_old"]):
            last.setdefault(_key(r["market"], aliases), r)
        for m in sorted(near, key=lambda m: dist[m]):
            r = last.get(_key(m))
            if r:
                latest.append({"mandi": m, "mandi_kn": names_kn.get(m), "road_km": dist[m],
                               "modal_price": r["modal_price"],
                               "price_date": r["date"], "days_old": r["days_old"], "variety": r["variety"],
                               "source": r.get("source")})  # fmt: skip
    return {"options": opts, "nearest": nearest and nearest["mandi"], "best": best and best["mandi"],
            "break_even_total": break_even, "latest": latest, "skipped": skipped,
            "compared": {"variety": variety, "grade": grade, "kmv_variety": k_variety,
                         "kmv_grade": k_grade}}  # fmt: skip


def compare(
    crop: str,
    village: dict,
    quantity: float,
    unit: str,
    kg_per_bag: float | None = None,
    extra_cost: float | None = None,
    today=None,
) -> dict:
    if crop not in allowed_crops():
        raise ValueError("crop is not in the where-to-sell list (config/sell_crops.yaml)")
    import pandas as pd

    from maaru.agent.options import alias_map, mandi_names
    from maaru.data import live
    from maaru.geo.distances import osrm_table

    q = quantity_quintals(crop, quantity, unit, kg_per_bag)
    cfg = yaml.safe_load((REPO_ROOT / "config" / "mandis.yaml").read_text(encoding="utf-8"))["mandis"]
    mandis = [m for m in cfg if m["lat"]]
    dist = {str(k): float(v) for k, v in osrm_table([village], mandis).set_index("mandi")["road_km"].items()}
    ref = live.last_refresh()
    if ref is None:
        raise AssumptionMissing("no live prices fetched yet")
    df, _ = live.load_refresh(ref)
    board = live.board(df, crop, today=today)
    from maaru.data import kmv_live

    kmv = kmv_live.rows(crop, today)  # second official source (D89); never blocks: errors give no rows
    cov = pd.read_csv(sorted((REPO_ROOT / "reports" / "data").glob("coverage_*.csv"))[-1])
    # D32 reporting record exists only for the main crops; for the rest it is unknown, never "irregular"
    eligible = (
        set(cov[(cov["commodity"] == crop) & cov["eligible"]]["market"])
        if crop in set(cov["commodity"])
        else None
    )
    out = rank(
        board["rows"],
        dist,
        eligible,
        [m["market"] for m in mandis],
        q,
        extra_cost,
        float(get_assumption("decision_policy.max_km_to_consider").value),
        int(get_assumption("live_prices.max_price_age_days_for_advice").value),
        alias_map(),
        {m: e.get("kn") for m, e in mandi_names().items()},
        kmv["rows"],
    )
    return {"crop": crop, "village": village["name"], "quantity": quantity, "unit": unit, "quantity_q": round(q, 3),
            "extra_cost": extra_cost, "fetched_at": ref.fetched_at,
            "kmv": {k: kmv[k] for k in ("mapped", "fetched_at", "error")} | {"source": kmv_live.SOURCE},
            "max_age_days": int(get_assumption("live_prices.max_price_age_days_for_advice").value),
            "max_km": float(get_assumption("decision_policy.max_km_to_consider").value), **out}  # fmt: skip
