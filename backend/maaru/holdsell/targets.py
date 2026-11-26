"""Sale-window targets, baselines and scores (F17 protocol §3, §6, §8).

Issue Monday t uses the index up to the week ending Sunday t-1, i.e. the week that starts at t-7d.
Sale window W(t, h): 4 ISO weeks starting on the first Monday on or after t + h calendar months.
y = median(log index over the observed weeks of W) - log index(t-1 week); valid if >=3 of 4 weeks observed.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

HORIZONS = (1, 2, 3, 4, 6)
RESEARCH_HORIZONS = (9,)
QUANTILES = (0.1, 0.25, 0.5, 0.75, 0.9)
WINDOW_WEEKS = 4
MIN_WINDOW_WEEKS = 3


def window_start(issue: pd.Timestamp, h: int) -> pd.Timestamp:
    d = issue + pd.DateOffset(months=h)
    return (d + pd.Timedelta(days=(7 - d.weekday()) % 7)).normalize()  # first Monday on/after


def make_targets(index: pd.DataFrame, horizons=HORIZONS) -> pd.DataFrame:
    """One row per (crop, issue Monday, h) with the base level, the window and y (NaN if not observable)."""
    rows = []
    for crop, g in index.groupby("crop"):
        s = g.set_index("week")["log_index"]
        weeks = s.index
        for t in weeks + pd.Timedelta(days=7):  # issue = Monday after each indexed week
            base = s.get(t - pd.Timedelta(days=7), np.nan)
            if not np.isfinite(base):
                continue
            for h in horizons:
                ws = window_start(t, h)
                win = s.reindex(pd.date_range(ws, periods=WINDOW_WEEKS, freq="W-MON"))
                obs = win.dropna()
                y = float(obs.median() - base) if len(obs) >= MIN_WINDOW_WEEKS else np.nan
                rows.append(
                    {
                        "crop": crop,
                        "issue": t,
                        "h": h,
                        "base_log": base,
                        "window_start": ws,
                        "target_end": ws + pd.Timedelta(days=7 * WINDOW_WEEKS - 1),
                        "y": y,
                    }
                )
    return pd.DataFrame(rows)


# ---- baselines (fitted only on rows whose target window ended before the cutoff) ----
def b1_table(train: pd.DataFrame) -> pd.DataFrame:
    """B1 seasonal ratio: empirical quantiles of y per (crop, ISO week of issue, h) over training years."""
    t = train.dropna(subset=["y"]).assign(isow=lambda d: d["issue"].dt.isocalendar().week.astype(int))
    q = t.groupby(["crop", "isow", "h"])["y"].quantile(list(QUANTILES)).unstack()
    q.columns = [f"q{c:g}" for c in q.columns]
    q["n_years"] = t.groupby(["crop", "isow", "h"])["y"].size()
    return q.reset_index()


def b1_loo_median(train: pd.DataFrame) -> pd.Series:
    """B1 seasonal median for TRAINING rows without the row's own outcome (leave-one-out within its
    (crop, ISO week, h) cell, i.e. leave-one-year-out: one issue per ISO week per year). Using the full-train
    table on training rows would put each row's own y inside its feature (target leakage; protocol v2)."""
    t = train[["crop", "h", "y"]].assign(isow=train["issue"].dt.isocalendar().week.astype(int).to_numpy())
    t = t[t["y"].notna()].sort_values(["crop", "isow", "h", "y"], kind="mergesort")
    g = t.groupby(["crop", "isow", "h"], sort=False)
    n = g["y"].transform("size").to_numpy()
    r = g.cumcount().to_numpy()  # rank of the row's own y in its cell
    start = np.arange(len(t)) - r  # position of the cell's first (smallest) value
    y = t["y"].to_numpy()
    m = n - 1  # values left after dropping the row itself

    def nth_without_self(k: np.ndarray) -> np.ndarray:
        """k-th smallest (0-based) of the cell with the row's own value removed."""
        pos = start + np.where(k < r, k, k + 1)
        return y[np.clip(pos, 0, len(y) - 1)]

    k_lo = np.maximum((m - 1) // 2, 0)
    k_hi = np.maximum(m // 2, 0)
    med = np.where(m % 2 == 1, nth_without_self(k_lo), (nth_without_self(k_lo) + nth_without_self(k_hi)) / 2)
    med = np.where(m >= 1, med, np.nan)
    return pd.Series(med, index=t.index).reindex(train.index)


def predict_b1(rows: pd.DataFrame, table: pd.DataFrame) -> pd.DataFrame:
    r = rows.assign(isow=lambda d: d["issue"].dt.isocalendar().week.astype(int))
    return r.merge(table, on=["crop", "isow", "h"], how="left")


def predict_b2(rows: pd.DataFrame, history: pd.DataFrame) -> pd.Series:
    """B2: last year's realised y for the issue 52 weeks earlier (its window ended long before t)."""
    prev = history[["crop", "issue", "h", "y"]].assign(issue=lambda d: d["issue"] + pd.Timedelta(weeks=52))
    return rows.merge(prev.rename(columns={"y": "b2"}), on=["crop", "issue", "h"], how="left")["b2"]


# ---- scores ----
def pinball(y: np.ndarray, qhat: np.ndarray, q: float) -> np.ndarray:
    d = y - qhat
    return np.maximum(q * d, (q - 1) * d)


def coverage(y, lo, hi) -> float:
    ok = np.isfinite(y) & np.isfinite(lo) & np.isfinite(hi)
    return float(((y[ok] >= lo[ok]) & (y[ok] <= hi[ok])).mean()) if ok.any() else float("nan")
