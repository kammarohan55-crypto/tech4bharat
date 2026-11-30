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
from dataclasses import replace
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


def mandi_names() -> dict[str, dict]:
    """config/mandi_names.yaml: Kannada name and hand-checked feed aliases per pilot mandi (D86)."""
    p = REPO_ROOT / "config" / "mandi_names.yaml"
    return yaml.safe_load(p.read_text(encoding="utf-8"))["mandis"] if p.exists() else {}


def alias_map() -> dict[str, str]:
    """name key -> config market, for the config name and every checked alias."""
    out: dict[str, str] = {}
    for market, e in mandi_names().items():
        for n in [market, *(e.get("aliases") or [])]:
            out[_key(n)] = market
    return out


def canonical(feed_name: str, aliases: dict[str, str] | None = None) -> str:
    """The key a feed's market name matches on: the config market's key when it is a known alias."""
    aliases = alias_map() if aliases is None else aliases
    k = _key(feed_name)
    return _key(aliases[k]) if k in aliases else k


def match_village(name: str) -> dict:
    vs, q = load_places(VILLAGES_RAW), name.strip()
    exact = [v for v in vs if v["name"].lower() == q.lower() or (v["name_kn"] or "") == q]
    if len(exact) == 1:
        return {"match": exact[0], "candidates": []}
    if exact:  # same name in several places: towns first, then let the farmer pick
        return {
            "match": None,
            "candidates": sorted(exact, key=lambda v: v["kind"] not in ("town", "city"))[:3],
        }
    starts = [v for v in vs if v["name"].lower().startswith(q.lower())]
    close = difflib.get_close_matches(q, [v["name"] for v in vs], n=3, cutoff=0.75)
    cands = sorted(starts, key=lambda v: (v["kind"] not in ("town", "city"), len(v["name"])))[:3]
    cands += [v for v in vs if v["name"] in close and v not in cands][: 3 - len(cands)]
    return {"match": None, "candidates": cands}


def farmer_transport_per_crate(transport: dict | None, crop: str, road_km: float) -> tuple[float, str] | None:
    """The farmer's own transport cost for a mandi `road_km` away, in Rs/crate (D82), or None if not entered.
    per_crate / per_quintal: the same charge to every mandi, as the farmer stated it.
    per_km: rate x road km (x 2 if the farmer said the vehicle is paid both ways) / crates per trip."""
    if not transport:
        return None
    from maaru.costs.units import crates_per_quintal

    amt, basis = float(transport["amount"]), transport["basis"]
    if basis == "per_crate":
        return amt, f"transport: your Rs {amt:g}/crate"
    if basis == "per_quintal":
        cpq, _ = crates_per_quintal(crop)
        return amt / cpq, f"transport: your Rs {amt:g}/quintal"
    if basis == "per_km":
        legs = 2 if transport["both_ways"] else 1
        per_crate = amt * road_km * legs / int(transport["crates_per_trip"])
        way = "both ways" if legs == 2 else "one way"
        return (
            per_crate,
            f"transport: your Rs {amt:g}/km, {way}, {int(transport['crates_per_trip'])} crates/trip",
        )
    raise ValueError(f"unknown transport basis {basis!r}")


def options_for(
    crop: str,
    village: dict,
    commission_pct: float | None = None,
    today: date | None = None,
    transport: dict | None = None,
    costs: dict | None = None,
) -> dict:
    """`commission_pct` and `costs` (crate_hire, hamali, transit_loss_pct) are the farmer's own numbers (D83).
    Anything not entered is left out and named in the advice; no grid value or old figure is applied."""
    costs = costs or {}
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

    aliases = alias_map()
    vg = Counter((r["variety"], r["grade"]) for r in fresh).most_common(1)
    variety, grade = vg[0][0] if vg else (None, None)
    by_key: dict = {}
    for r in sorted(
        (r for r in fresh if (r["variety"], r["grade"]) == (variety, grade)), key=lambda r: r["days_old"]
    ):
        by_key.setdefault(canonical(r["market"], aliases), r)
    max_km = float(get_assumption("decision_policy.max_km_to_consider").value)
    max_age = int(get_assumption("live_prices.max_price_age_days_for_advice").value)
    import pandas as pd

    cov = pd.read_csv(sorted((REPO_ROOT / "reports" / "data").glob("coverage_*.csv"))[-1])
    eligible = set(cov[(cov["commodity"] == crop) & cov["eligible"]]["market"])
    base = Scenario(
        commission_pct=commission_pct,
        live=True,
        transit_loss_pct=costs.get("transit_loss_pct"),
        crate_hire_per_crate=costs.get("crate_hire"),
        hamali_per_crate=costs.get("hamali"),
    )
    entered = {
        "commission": commission_pct is not None,
        "crate_hire": costs.get("crate_hire") is not None,
        "hamali": costs.get("hamali") is not None,
        "transit_loss": costs.get("transit_loss_pct") is not None,
        "transport": bool(transport),
    }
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
        ft = farmer_transport_per_crate(transport, crop, km)
        sc = base if ft is None else replace(base, transport_per_crate=ft[0], transport_label=ft[1])
        res = net_per_quintal(crop, r["modal_price"], km, sc)
        per_crate = inr_per_crate(res.net_per_quintal, crop)
        opts.append({"mandi": m["market"], "live_market_name": r["market"], "name_matched": True, "road_km": km,
                     "price_date": r["date"], "price_days_old": r["days_old"], "modal_price": r["modal_price"],
                     "net_per_quintal": res.net_per_quintal, "net_per_crate": round(per_crate[0], 2) if per_crate else None,
                     "components": res.components, "labels": res.labels, "source": r["source"]})  # fmt: skip
    opts.sort(key=lambda o: (-o["net_per_quintal"], o["road_km"]))  # tie -> nearer mandi first
    home = min(opts, key=lambda o: o["road_km"]) if opts else None
    # D82: with no vehicle cost entered, the farther mandi's lead is before transport. Say how much MORE per crate
    # its trip may cost than the trip to the nearest mandi before the lead is gone. Computed here; templates copy it.
    best, be = (opts[0] if opts else None), None
    if (
        not transport
        and best
        and home
        and best is not home
        and None not in (best["net_per_crate"], home["net_per_crate"])
    ):
        be = round(best["net_per_crate"] - home["net_per_crate"], 2)
    out = {"crop": crop, "village": village["name"], "fetched_at": ref.fetched_at, "options": opts[:3], "home": home,
           "compared": {"variety": variety, "grade": grade}, "commission_pct": commission_pct, "entered": entered,
           "transport_entered": bool(transport), "extra_transport_break_even_per_crate": be,
            "skipped": skipped, "basis": "latest real mandi prices (no forecast range yet)"}  # fmt: skip
    return json.loads(dumps(out))  # plain JSON types only (the case checkpointer can't store numpy numbers)


_LEFT_OUT = {  # D83: every cost the farmer did not enter is named in the advice, in their language
    "commission": ("commission", "ಕಮಿಷನ್"),
    "crate_hire": ("crate hire", "ಕ್ರೇಟ್ ಬಾಡಿಗೆ"),
    "hamali": ("loading charge (hamali)", "ಹಮಾಲಿ"),
    "transit_loss": ("loss on the way", "ದಾರಿಯಲ್ಲಿ ಆಗುವ ನಷ್ಟ"),
    "transport": ("transport", "ವಾಹನ ಖರ್ಚು"),
}


def _caveat(o: dict, lang: str) -> str:
    entered = o.get("entered") or {"transport": o.get("transport_entered", True)}
    kn = lang == "kn"
    out = [_LEFT_OUT[k][1 if kn else 0] for k in _LEFT_OUT if not entered.get(k, True)]
    if not out:
        return ""
    be = o.get("extra_transport_break_even_per_crate")
    best, home = (o.get("options") or [{}])[0].get("mandi"), (o.get("home") or {}).get("mandi")
    if kn:
        s = f" (ಇದರಲ್ಲಿ ಸೇರಿಸಿಲ್ಲ: {', '.join(out)}"
        if not entered.get("transport", True):
            s += "; ದೂರದ ಮಂಡಿಗೆ ವಾಹನ ಖರ್ಚು ಹೆಚ್ಚು"
            if be is not None:
                s += f"; {best} ಗೆ ಹೋಗುವ ವಾಹನ ಖರ್ಚು {home} ಗಿಂತ ಒಂದು ಕ್ರೇಟ್‌ಗೆ ₹{be} ಗಿಂತ ಕಡಿಮೆ ಹೆಚ್ಚಿದ್ದರೆ ಮಾತ್ರ ಅದು ಲಾಭ"
        return s + "; ನಿಮ್ಮ ಖರ್ಚುಗಳನ್ನು ಹಾಕಿದರೆ ಲೆಕ್ಕ ನಿಖರವಾಗುತ್ತದೆ)"
    s = f" (not included: {', '.join(out)}"
    if not entered.get("transport", True):
        s += "; farther mandis cost more to reach"
        if be is not None:
            s += f"; {best} is better only if its trip costs less than ₹{be} per crate more than the trip to {home}"
    return s + "; enter your own costs for a truer figure)"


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
