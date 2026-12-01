"""Two official price sources side by side, per mandi (D89): data.gov.in (S3/S3b) and Krishi Marata Vahini
(S21).

Each side is exactly what that source reported: its newest report for the mandi within the live window, with
its own date, variety and (KMV) arrivals. Nothing is averaged, converted or filled in; a mandi one source does
not report shows nothing on that side. Mandi names are matched only through hand-checked spellings
(config/mandi_names.yaml for the pilot mandis, config/market_spellings.yaml statewide).
"""

from __future__ import annotations

from collections import Counter
from datetime import date

import yaml

from maaru.config import REPO_ROOT
from maaru.costs.units import inr_per_kg


def market_aliases() -> dict[str, str]:
    """name key -> one market name, for the pilot mandis' spellings and the statewide checked pairs."""
    from maaru.agent.options import _key, alias_map

    out = dict(alias_map())
    p = REPO_ROOT / "config" / "market_spellings.yaml"
    for govt, kmv in yaml.safe_load(p.read_text(encoding="utf-8"))["pairs"]:
        out.setdefault(_key(govt), govt)
        out.setdefault(_key(kmv), govt)
    return out


def _newest(rows: list[dict], aliases: dict[str, str]) -> dict[str, dict]:
    """Newest report per mandi key; on the newest date, the source's most common variety and grade first."""
    from maaru.agent.options import canonical

    common = Counter((r["variety"], r["grade"]) for r in rows)
    order = sorted(
        rows, key=lambda r: (r["days_old"], -common[(r["variety"], r["grade"])], -r["modal_price"])
    )
    out: dict[str, dict] = {}
    for r in order:
        out.setdefault(canonical(r["market"], aliases), r)
    return out


def _side(r: dict | None) -> dict | None:
    if r is None:
        return None
    keep = (
        "market",
        "district",
        "variety",
        "grade",
        "date",
        "days_old",
        "min_price",
        "max_price",
        "modal_price",
    )
    out = {k: r[k] for k in keep}
    out["modal_per_kg"] = round(inr_per_kg(float(r["modal_price"])), 2)
    out["partial_day"] = bool(r.get("partial_day"))
    out["arrivals_q"] = r.get("arrivals_q")
    out["source"] = r.get("source")
    return out


def _label(govt: dict | None, kmv: dict | None) -> str:
    """A plain mandi name: the data.gov.in name without "APMC", else KMV's name in title case."""
    if govt is not None:
        name = " ".join(w for w in str(govt["market"]).split() if w.upper() != "APMC")
        return name or str(govt["market"])
    return str(kmv["market"]).title() if kmv is not None else ""


def side_by_side(govt_rows: list[dict], kmv_rows: list[dict], district: str | None = None) -> list[dict]:
    """One row per mandi with both sources' newest reports (either may be None)."""
    from maaru.agent.options import mandi_names

    aliases = market_aliases()
    g, k = _newest(govt_rows, aliases), _newest(kmv_rows, aliases)
    names = mandi_names()
    rows = []
    for key in sorted(set(g) | set(k)):
        a, b = g.get(key), k.get(key)
        if district:
            d = district.strip().lower()
            if not (
                (a and str(a["district"]).lower() == d)
                or (a is None and b and str(b["district"]).lower() == d)
            ):
                continue
        pilot = next((m for m in names if aliases.get(key) == m), None)
        rows.append(
            {
                "mandi": pilot or _label(a, b),
                "mandi_kn": (names.get(pilot) or {}).get("kn") if pilot else None,
                "district": (a or b or {}).get("district"),
                "govt": _side(a),
                "kmv": _side(b),
                "freshest_days": min(x["days_old"] for x in (a, b) if x is not None),
            }
        )
    return rows


def summary(kmv_rows: list[dict], today: date) -> dict | None:
    """Highest vs lowest among KMV reports: one variety and grade, one date, at least two mandis (as for
    data.gov.in, D42)."""
    import pandas as pd

    from maaru.data.live import _summary

    if not kmv_rows:
        return None
    df = pd.DataFrame(kmv_rows).assign(date=lambda d: pd.to_datetime(d["date"]))
    return _summary(df, today)
