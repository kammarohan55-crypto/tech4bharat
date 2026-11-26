"""Analog years and base rates: "this pattern happened before" (F17 protocol §9), computed by code only.

Candidates: issues in other years within +-1 ISO week of the current issue whose 6-month window has fully
realised (anchor + 6 months + 4 weeks <= t - 1 day). Key vector: pre-registered drivers per crop (price
position, rain departure, water anomaly, MSP gap), z-scored on the candidate set only, equal weights, RMS
distance, plus 1 for each regime-tag mismatch (ENSO phase). Keep K <= 5 within distance <= 1.0; fewer than
3 -> no close year. Analogs never change a forecast; they are evidence. Selection never looks at outcomes.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

KEY_DRIVERS = ["pos52", "sw_dep", "water_anom", "msp_gap"]
MAX_K, MIN_K, MAX_DIST = 5, 3, 1.0


def enso_phase(oni: float) -> str:
    if not np.isfinite(oni):
        return "unknown"
    return "el_nino" if oni >= 0.5 else "la_nina" if oni <= -0.5 else "neutral"


def find(feats: pd.DataFrame, crop: str, t: pd.Timestamp, drivers=KEY_DRIVERS) -> dict:
    """feats: one row per (crop, issue) with drivers and 'enso'. Returns the analog years with distances."""
    f = feats[feats["crop"] == crop].copy()
    cur = f[f["issue"] == t]
    if cur.empty:
        return {"analogs": [], "reason": "no driver values for this issue"}
    cur = cur.iloc[0]
    w = t.isocalendar().week
    iso = f["issue"].dt.isocalendar().week.astype(int)
    near = (np.abs(iso - w) <= 1) | (np.abs(iso - w) >= 51)  # +-1 week, across the year end
    realised = f["issue"] + pd.DateOffset(months=6) + pd.Timedelta(weeks=4) <= t - pd.Timedelta(days=1)
    cand = f[near & realised & (f["issue"].dt.year != t.year)]
    use = [d for d in drivers if pd.notna(cur.get(d)) and cand[d].notna().sum() >= MIN_K]
    if not use or cand.empty:
        return {"analogs": [], "reason": "not enough past years with these drivers", "drivers": use}
    cand = cand.dropna(subset=use)
    cand = cand.loc[cand.groupby(cand["issue"].dt.year)["issue"].idxmin()]  # one anchor per past year
    mu, sd = cand[use].mean(), cand[use].std(ddof=0).replace(0, np.nan)
    z = (cand[use] - mu) / sd
    zc = (cur[use].astype(float) - mu) / sd
    dist = np.sqrt(((z - zc) ** 2).mean(axis=1))
    dist = dist + (cand["enso"] != cur.get("enso", "unknown")).astype(float)
    cand = cand.assign(distance=dist).sort_values("distance")
    close = cand[cand["distance"] <= MAX_DIST].head(MAX_K)
    out = [
        {
            "year": int(r["issue"].year),
            "anchor": r["issue"],
            "distance": float(r["distance"]),
            "drivers": {d: float(r[d]) for d in use},
            "enso": r.get("enso"),
        }
        for _, r in close.iterrows()
    ]
    return {
        "analogs": out if len(out) >= MIN_K else [],
        "drivers": use,
        "current": {d: float(cur[d]) for d in use},
        "enso": cur.get("enso"),
        "reason": None if len(out) >= MIN_K else "no close past year",
    }


def outcomes(analogs: list[dict], crop: str, targets_df: pd.DataFrame) -> list[dict]:
    """Attach what actually happened after each analog anchor: y per horizon (as % change)."""
    t = targets_df[targets_df["crop"] == crop]
    res = []
    for a in analogs:
        r = t[t["issue"] == a["anchor"]]
        res.append(
            {
                **a,
                "change_pct": {
                    int(h): float(100 * (np.exp(y) - 1))
                    for h, y in zip(r["h"], r["y"], strict=True)
                    if np.isfinite(y)
                },
            }
        )
    return res


def base_rate(crop: str, t: pd.Timestamp, h: int, targets_df: pd.DataFrame) -> dict:
    """Across ALL past years (same ISO week +-1, realised before t): how often the window was higher."""
    d = targets_df[(targets_df["crop"] == crop) & (targets_df["h"] == h)].dropna(subset=["y"])
    w = t.isocalendar().week
    iso = d["issue"].dt.isocalendar().week.astype(int)
    d = d[((np.abs(iso - w) <= 1) | (np.abs(iso - w) >= 51)) & (d["target_end"] < t)]
    yearly = d.groupby(d["issue"].dt.year)["y"].median()
    if yearly.empty:
        return {"years": 0}
    return {
        "years": int(len(yearly)),
        "years_up": int((yearly > 0).sum()),
        "median_change_pct": float(100 * (np.exp(yearly.median()) - 1)),
        "worst_change_pct": float(100 * (np.exp(yearly.min()) - 1)),
        "best_change_pct": float(100 * (np.exp(yearly.max()) - 1)),
        "first_year": int(yearly.index.min()),
        "last_year": int(yearly.index.max()),
    }
