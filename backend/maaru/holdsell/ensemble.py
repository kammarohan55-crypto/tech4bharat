"""Protocol v3 V6: quantile-wise weighted mean of the candidate forecasts, weights that adapt over time.
At each walk-forward cutoff c and horizon h, a component's weight is 1 / its mean pinball loss on outcomes
that had matured before c (target_end < c) from issues in the previous 3 years. Until 30 such outcomes exist
the weights are equal. Only rows every component forecast are combined. The result is raw (uncalibrated); the
run recorder applies the protocol §6 conformal calibration on top, as for every candidate."""

from __future__ import annotations

import numpy as np
import pandas as pd

from maaru.holdsell.targets import QUANTILES, pinball

QCOLS = [f"q{q:g}" for q in QUANTILES]
KEY = ["crop", "issue", "h"]
TRAIL_YEARS, MIN_MATURED = 3, 30


def _loss(df: pd.DataFrame) -> np.ndarray:
    y = df["y"].to_numpy()
    return np.mean([pinball(y, df[c].to_numpy(), q) for c, q in zip(QCOLS, QUANTILES, strict=True)], axis=0)


def combine(components: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """components: name -> raw walk-forward predictions (KEY, cutoff, target_end, y, vol13, QCOLS).
    Returns (ensemble raw predictions, weights used per cutoff x h x component)."""
    names = list(components)
    base = None
    for n in names:
        c = components[n][[*KEY, "cutoff", "target_end", "y", "vol13", *QCOLS]].dropna(subset=QCOLS)
        c = c.rename(columns={q: f"{q}__{n}" for q in QCOLS})
        base = (
            c if base is None else base.merge(c[[*KEY, *[f"{q}__{n}" for q in QCOLS]]], on=KEY, how="inner")
        )
    base = base.sort_values(["cutoff", "h", "crop", "issue"]).reset_index(drop=True)
    losses = {n: _loss(base.rename(columns={f"{q}__{n}": q for q in QCOLS})) for n in names}
    out_rows, wlog = [], []
    for (c, h), g in base.groupby(["cutoff", "h"], sort=True):
        hist = base[
            (base["h"] == h)
            & (base["target_end"] < c)
            & (base["cutoff"] >= c - pd.DateOffset(years=TRAIL_YEARS))
        ]
        hist = hist.dropna(subset=["y"])
        if len(hist) >= MIN_MATURED:
            inv = np.array([1.0 / max(losses[n][hist.index].mean(), 1e-9) for n in names])
        else:
            inv = np.ones(len(names))
        w = inv / inv.sum()
        wlog += [
            {"cutoff": c, "h": h, "component": n, "weight": float(wi), "matured": len(hist)}
            for n, wi in zip(names, w, strict=True)
        ]
        e = g[[*KEY, "cutoff", "target_end", "y", "vol13"]].copy()
        for q in QCOLS:
            e[q] = sum(wi * g[f"{q}__{n}"].to_numpy() for n, wi in zip(names, w, strict=True))
        out_rows.append(e)
    ens = pd.concat(out_rows, ignore_index=True)
    ens[QCOLS] = np.sort(ens[QCOLS].to_numpy(), axis=1)
    return ens, pd.DataFrame(wlog)
