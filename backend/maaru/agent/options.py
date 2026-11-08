"""Today's selling options for a farmer (F5, live): latest real prices x road distance x F2 costs.

* Village matched to OSM villages (exact, then close-name candidates for the farmer to pick).
* Road distances village -> cluster mandis via OSRM (one cached table call).
* Prices: the live board's latest report per mandi (dated, sourced). Live mandi names are matched to
  config/mandis.yaml by a loose name key (case, 'APMC', Bengaluru/Bangalore), shown as 'name-matched'.
* Net via maaru.costs.net with commission as an explicit sensitivity value and every exclusion labelled.
Forecast ranges (P10/P90) join from the P4 model once it runs on live data; until then options say
"latest price" and give no fake range.
"""

from __future__ import annotations

import difflib
import json
from datetime import date

import yaml

from maaru.config import REPO_ROOT, AssumptionMissing, get_assumption
from maaru.costs.net import Scenario, net_per_quintal
from maaru.costs.units import inr_per_crate
from maaru.data import live
from maaru.geo.distances import osrm_table
from maaru.geo.osm import load_places

VILLAGES_RAW = REPO_ROOT / "data" / "raw" / "osm" / "2026-11-07" / "villages_overpass.json"


def _key(name: str) -> str:
    s = str(name).lower().replace("bengaluru", "bangalore")
    s = "".join(c if c.isalnum() else " " for c in s)
    return " ".join(w for w in s.split() if w != "apmc")


def match_village(name: str) -> dict:
    vs, q = load_places(VILLAGES_RAW), name.strip()
    exact = [v for v in vs if v["name"].lower() == q.lower() or (v["name_kn"] or "") == q]
    if len(exact) == 1:
        return {"match": exact[0], "candidates": []}
    if exact:  # same name in several places: towns first, then let the farmer pick
        return {"match": None, "candidates": sorted(exact, key=lambda v: v["kind"] not in ("town", "city"))[:3]}
    starts = [v for v in vs if v["name"].lower().startswith(q.lower())]
    close = difflib.get_close_matches(q, [v["name"] for v in vs], n=3, cutoff=0.75)
    cands = sorted(starts, key=lambda v: (v["kind"] not in ("town", "city"), len(v["name"])))[:3]
    cands += [v for v in vs if v["name"] in close and v not in cands][: 3 - len(cands)]
    return {"match": None, "candidates": cands}


def options_for(
    crop: str, village: dict, commission_pct: float, transport_multiplier: float, today: date | None = None
) -> dict:
    mandis = [
        m
        for m in yaml.safe_load((REPO_ROOT / "config" / "mandis.yaml").read_text(encoding="utf-8"))["mandis"]
        if m["lat"]
    ]
    dist = osrm_table([village], mandis).set_index("mandi")["road_km"]
    ref = live.last_refresh()
    if ref is None:
        raise AssumptionMissing("no live prices fetched yet")
    df, _ = live.load_refresh(ref)
    board = live.board(df, crop, today=today)
    # Like-for-like (D42/D60): compare ONE variety+grade — the most common among fresh reports — and the newest
    # report per mandi (board rows are sorted by price, so never take "the first row").
    max_age_live = int(get_assumption("live_prices.max_price_age_days_for_advice").value)
    fresh = [r for r in board["rows"] if r["days_old"] <= max_age_live]
    from collections import Counter

    vg = Counter((r["variety"], r["grade"]) for r in fresh).most_common(1)
    variety, grade = vg[0][0] if vg else (None, None)
    by_key: dict = {}
    for r in sorted(
        (r for r in fresh if (r["variety"], r["grade"]) == (variety, grade)), key=lambda r: r["days_old"]
    ):
        by_key.setdefault(_key(r["market"]), r)
    max_km = float(get_assumption("decision_policy.max_km_to_consider").value)
    max_age = int(get_assumption("live_prices.max_price_age_days_for_advice").value)
    import pandas as pd

    cov = pd.read_csv(sorted((REPO_ROOT / "reports" / "data").glob("coverage_*.csv"))[-1])
    eligible = set(cov[(cov["commodity"] == crop) & cov["eligible"]]["market"])
    sc = Scenario(transport_multiplier=transport_multiplier, commission_pct=commission_pct)
    opts, skipped = [], []
    for m in mandis:
        km = dist.get(m["market"])
        r = by_key.get(_key(m["market"]))
        if km is None or km > max_km:
            skipped.append(
                {"mandi": m["market"], "reason": f"farther than {max_km:g} km" if km else "no route"}
            )
            continue
        if m["market"] not in eligible:
            skipped.append(
                {"mandi": m["market"], "reason": "not reliable enough (pre-2023 reporting rate, D32)"}
            )
            continue
        if r is None or r["days_old"] > max_age:
            skipped.append(
                {
                    "mandi": m["market"],
                    "reason": f"no price in the last {max_age} day(s)"
                    + (f" (latest {r['date']})" if r else ""),
                }
            )
            continue
        res = net_per_quintal(crop, r["modal_price"], km, sc)
        per_crate = inr_per_crate(res.net_per_quintal, crop)
        opts.append({"mandi": m["market"], "live_market_name": r["market"], "name_matched": True, "road_km": km,
                     "price_date": r["date"], "price_days_old": r["days_old"], "modal_price": r["modal_price"],
                     "net_per_quintal": res.net_per_quintal, "net_per_crate": round(per_crate[0], 2) if per_crate else None,
                     "components": res.components, "labels": res.labels, "source": r["source"]})  # fmt: skip
    opts.sort(key=lambda o: (-o["net_per_quintal"], o["road_km"]))  # tie -> nearer mandi first
    home = min(opts, key=lambda o: o["road_km"]) if opts else None
    out = {"crop": crop, "village": village["name"], "fetched_at": ref.fetched_at, "options": opts[:3], "home": home,
           "compared": {"variety": variety, "grade": grade}, "commission_assumed_pct": commission_pct,
            "skipped": skipped, "basis": "latest real mandi prices (no forecast range yet)"}  # fmt: skip
    return json.loads(dumps(out))  # plain JSON types only (the case checkpointer can't store numpy numbers)


def _caveat(o: dict, lang: str) -> str:
    c = o.get("commission_assumed_pct")
    if lang == "kn":
        return f" (ಹಮಾಲಿ ಮತ್ತು ಸಾಗಣೆ ನಷ್ಟ ಕಳೆಯುವ ಮೊದಲು; ಕಮಿಷನ್ {c}% ಊಹೆ, ಇನ್ನೂ ತಿಳಿದಿಲ್ಲ)"
    return f" (before hamali and transit loss; commission {c}% assumed, not yet known)"


def explain(o: dict, lang: str = "en") -> str:
    """Template only: every number is copied from the engine output (golden rule 5); exclusions stay attached."""
    return (
        _explain(o, lang)
        .replace(" You decide.", _caveat(o, lang) + " You decide.")
        .replace(" ಅಂತಿಮ ನಿರ್ಧಾರ ನಿಮ್ಮದು.", _caveat(o, lang) + " ಅಂತಿಮ ನಿರ್ಧಾರ ನಿಮ್ಮದು.")
    )


def _explain(o: dict, lang: str = "en") -> str:
    best, home = (o["options"] or [None])[0], o["home"]
    if not best or not home:
        return (
            "No reachable mandi has a recent price report."
            if lang == "en"
            else "ಹತ್ತಿರದ ಯಾವ ಮಂಡಿಯಲ್ಲೂ ಇತ್ತೀಚಿನ ದರ ವರದಿ ಇಲ್ಲ."
        )
    diff = round(best["net_per_quintal"] - home["net_per_quintal"], 2)
    if best["mandi"] == home["mandi"]:
        if lang == "kn":
            return (f"ಇಂದು ನಿಮ್ಮ ಹತ್ತಿರದ ವಿಶ್ವಾಸಾರ್ಹ ಮಂಡಿ {home['mandi']} ಉತ್ತಮ: ಕ್ವಿಂಟಾಲ್‌ಗೆ ₹{home['net_per_quintal']} ಕೈಗೆ "
                    f"({home['price_date']} ದರ). ಅಂತಿಮ ನಿರ್ಧಾರ ನಿಮ್ಮದು.")  # fmt: skip
        return (f"Today your nearest reliable mandi, {home['mandi']}, is the best option: ₹{home['net_per_quintal']} "
                f"per quintal in hand (price of {home['price_date']}). You decide.")  # fmt: skip
    if lang == "kn":
        return (f"{best['mandi']} ಮಂಡಿಯಲ್ಲಿ ಕ್ವಿಂಟಾಲ್‌ಗೆ ₹{best['net_per_quintal']} ಕೈಗೆ ಸಿಗಬಹುದು ({best['price_date']} ದರ). "
                f"{home['mandi']} ಗಿಂತ ₹{diff} ಹೆಚ್ಚು. ಅಂತಿಮ ನಿರ್ಧಾರ ನಿಮ್ಮದು.")  # fmt: skip
    return (f"{best['mandi']} may give ₹{best['net_per_quintal']} per quintal in hand (price of {best['price_date']}), "
            f"₹{diff} more than {home['mandi']}. You decide.")  # fmt: skip


def dumps(o: dict) -> str:
    return json.dumps(o, ensure_ascii=False, default=lambda x: x.item() if hasattr(x, "item") else str(x))
