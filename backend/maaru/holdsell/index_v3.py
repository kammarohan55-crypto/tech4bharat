"""F17 v3 Karnataka price index from Krishi Marata Vahini (S21), point in time (protocol v3 §2).

Why: the v1/v2 index (S3b, strict membership) had a value in only 17-75 of the last 104 weeks for most crops,
although 3+ markets reported almost every week. KMV is Karnataka's own APMC report (prices in Rs/quintal and
arrivals in quintals for every market, 2002 -> yesterday).

Construction per crop (every rule uses only weeks <= w-1 except the week's own observation):
- member series = market x variety; weekly price = median daily modal over the ISO week (Mon-Sun);
  weekly arrivals = sum of daily arrivals;
- weekly outlier: dropped when |log p - trailing 13-week median of the series| > log 2 (price doubled or
  halved against its own recent level; needs >= 4 earlier weeks, else kept);
- member at week w: observed at w and in >= 4 of the trailing 26 weeks;
- basis = trailing 26-week median of (log p - cross-sectional median of log p), >= 4 earlier weeks;
- weight = the series' arrivals over the trailing 52 weeks (>= 1 quintal), so the index follows where farmers
  actually sell;
- index I_w = arrivals-weighted median over members of (log p - basis); needs >= 3 members, else NaN.
Nothing is interpolated. Index week w is known once week w ends (available Monday w+7, trade date + 1 day).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

OUTLIER_LOG = float(np.log(2.0))
OUTLIER_WEEKS, MIN_HISTORY = 13, 4
MEMBER_WINDOW, MEMBER_MIN = 26, 4
BASIS_WINDOW = 26
WEIGHT_WINDOW = 52
MIN_MEMBERS = 3


def kmv_weekly(daily: pd.DataFrame) -> pd.DataFrame:
    """Daily KMV rows -> weekly member rows (crop, market, variety, week, price, arrivals, days)."""
    d = daily[(daily["modal_price"] > 0) & daily["modal_price"].notna()].copy()
    ok = (d["min_price"].isna() | d["max_price"].isna() | (d["min_price"] <= 0) | (d["max_price"] <= 0)) | (
        (d["modal_price"] >= d["min_price"] * 0.999) & (d["modal_price"] <= d["max_price"] * 1.001)
    )
    d = d[ok]
    d["week"] = (d["date"] - pd.to_timedelta(d["date"].dt.weekday, unit="D")).dt.normalize()
    d["variety"] = d["variety"].fillna("").astype(str).str.strip().str.upper()
    g = d.groupby(["crop", "market", "variety", "week"], observed=True)
    return g.agg(
        price=("modal_price", "median"), arrivals=("arrivals", "sum"), days=("date", "nunique")
    ).reset_index()


def _weighted_median(values: np.ndarray, weights: np.ndarray) -> float:
    o = np.argsort(values)
    v, w = values[o], weights[o]
    c = np.cumsum(w)
    return float(v[np.searchsorted(c, 0.5 * c[-1])])


def crop_index(wk: pd.DataFrame) -> pd.DataFrame:
    """Index for ONE crop from its weekly member rows. Returns week, log_index, members, reporting."""
    key = wk["market"].astype(str) + " | " + wk["variety"].astype(str)
    P = np.log(wk.assign(k=key).pivot_table(index="week", columns="k", values="price", aggfunc="median"))
    A = wk.assign(k=key).pivot_table(index="week", columns="k", values="arrivals", aggfunc="sum")
    full = pd.date_range(P.index.min(), P.index.max(), freq="W-MON")
    P, A = P.reindex(full), A.reindex(full).reindex(columns=P.columns)
    # weekly outliers against the series' own trailing median (earlier weeks only)
    med = P.rolling(OUTLIER_WEEKS, min_periods=MIN_HISTORY).median().shift(1)
    P = P.where(~((P - med).abs() > OUTLIER_LOG))
    rep = P.notna()
    cnt = rep.rolling(MEMBER_WINDOW, min_periods=1).sum().shift(1)
    member = rep & (cnt >= MEMBER_MIN)
    dev = P.sub(P.median(axis=1), axis=0)
    basis = dev.rolling(BASIS_WINDOW, min_periods=MEMBER_MIN).median().shift(1)
    adj = (P - basis).where(member & basis.notna())
    w = A.fillna(0).rolling(WEIGHT_WINDOW, min_periods=1).sum().shift(1).clip(lower=1.0)
    out_idx, out_n = [], []
    for i in range(len(full)):
        a = adj.iloc[i].to_numpy()
        m = np.isfinite(a)
        n = int(m.sum())
        out_n.append(n)
        out_idx.append(_weighted_median(a[m], w.iloc[i].to_numpy()[m]) if n >= MIN_MEMBERS else np.nan)
    return pd.DataFrame(
        {"week": full, "log_index": out_idx, "members": out_n, "reporting": rep.sum(axis=1).to_numpy()}
    )


def build_index(daily: pd.DataFrame, crops: list[str] | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    wk = kmv_weekly(daily if crops is None else daily[daily["crop"].isin(crops)])
    parts = []
    for crop, g in wk.groupby("crop"):
        idx = crop_index(g)
        idx.insert(0, "crop", crop)
        parts.append(idx)
    idx = pd.concat(parts, ignore_index=True)
    idx["source"] = "S21 KMV (v3 index)"
    return wk, idx
