"""Normalised split-conformal calibration of the quantile bands, applied in walk-forward order (protocol §6).

At each cutoff c the 80% band (q0.1, q0.9) and the 50% band (q0.25, q0.75) are widened or narrowed using the
OUT-OF-SAMPLE predictions made at earlier cutoffs whose sale windows had already ended before c (last
CAL_YEARS years, per horizon). Scores are normalised by the crop's trailing 13-week volatility (known at
issue).
Because the correction is recomputed every month from newly matured outcomes, the bands adapt over time;
nothing after c is ever used. The median is never moved.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

CAL_YEARS = 3
MIN_CAL = 30
BANDS = (("q0.1", "q0.9", 0.80), ("q0.25", "q0.75", 0.50))


def _scale(df: pd.DataFrame) -> np.ndarray:
    v = df["vol13"].to_numpy(dtype=float) if "vol13" in df else np.ones(len(df))
    valid = np.isfinite(v) & (v > 0)
    return np.where(valid, v, np.median(v[valid]) if valid.any() else 1.0)


def _issue_scales(fold: pd.DataFrame) -> np.ndarray:
    """For a missing scale, only the same or earlier issues in this fold can supply its fallback."""
    if "vol13" not in fold:
        return np.ones(len(fold))
    values = fold["vol13"].to_numpy(dtype=float)
    valid = np.isfinite(values) & (values > 0)
    issues = fold["issue"].to_numpy()
    scales = values.copy()
    for issue in np.unique(issues[~valid]):
        known = values[valid & (issues <= issue)]
        scales[(issues == issue) & ~valid] = np.median(known) if len(known) else 1.0
    return scales


def offsets(hh: pd.DataFrame, levels: tuple[float, float] = (0.8, 0.5)) -> dict[tuple[str, str], float]:
    """Normalised split-conformal offsets for one horizon from matured RAW out-of-sample predictions."""
    s_h = _scale(hh)
    out = {}
    for (lo, hi, _), level in zip(BANDS, levels, strict=True):
        e = np.maximum(hh[lo] - hh["y"], hh["y"] - hh[hi]).to_numpy() / s_h
        n = len(e)
        out[(lo, hi)] = float(np.quantile(e, min(1.0, np.ceil((n + 1) * level) / n)))
    return out


def apply(pred: pd.DataFrame) -> pd.DataFrame:
    out = pred.copy()
    out["cal_n"] = 0
    for c in sorted(out["cutoff"].unique()):
        cur = out["cutoff"] == c
        # scores come from the RAW (uncalibrated) past predictions, never from already-adjusted bands
        hist = pred[(pred["target_end"] < c) & (pred["cutoff"] >= c - pd.DateOffset(years=CAL_YEARS))].dropna(
            subset=["y"]
        )
        for h in out.loc[cur, "h"].unique():
            hh = hist[hist["h"] == h]
            m = cur & (out["h"] == h)
            if len(hh) < MIN_CAL:
                continue
            s = _issue_scales(out[m])
            for (lo, hi), qhat in offsets(hh).items():
                out.loc[m, lo] = out.loc[m, lo] - qhat * s
                out.loc[m, hi] = out.loc[m, hi] + qhat * s
            out.loc[m, "cal_n"] = len(hh)
    cols = ["q0.1", "q0.25", "q0.5", "q0.75", "q0.9"]
    out[cols] = np.sort(out[cols].to_numpy(), axis=1)  # keep order (the median is unchanged by construction)
    return out
