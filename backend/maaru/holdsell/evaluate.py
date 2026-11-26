"""Walk-forward evaluation shared by baselines and models (F17 protocol §3, §6, §8).

Cutoffs = first Monday of each month from TEST_START. At each cutoff a predictor is fitted on rows whose
sale window ENDED before the cutoff (purge; asserted) and predicts issues in [cutoff, next cutoff).
Development scoring keeps only rows with target_end <= DEV_END; lockbox rows never reach a score here
(the lockbox runner is separate).
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd

from maaru.holdsell import DEV_END, TEST_START
from maaru.holdsell.targets import QUANTILES, b1_table, pinball, predict_b1

QCOLS = [f"q{q:g}" for q in QUANTILES]


class LeakageError(AssertionError):
    pass


def cutoffs(start: str = TEST_START, end: str = DEV_END) -> list[pd.Timestamp]:
    months = pd.date_range(pd.Timestamp(start), pd.Timestamp(end), freq="MS")
    return [m + pd.Timedelta(days=(7 - m.weekday()) % 7) for m in months]


def walk_forward(
    rows: pd.DataFrame, fit_predict: Callable, end: str = DEV_END, start: str = TEST_START
) -> pd.DataFrame:
    """rows: make_targets output (+ any feature columns). Returns test rows with QCOLS predictions."""
    cuts = cutoffs(start=start, end=end)
    out = []
    for i, c in enumerate(cuts):
        nxt = cuts[i + 1] if i + 1 < len(cuts) else c + pd.DateOffset(months=1)
        train = rows[(rows["target_end"] < c) & rows["y"].notna()]
        test = rows[(rows["issue"] >= c) & (rows["issue"] < nxt)]
        if train.empty or test.empty:
            continue
        # purge: every training label must be fully observed before the first test issue of this fold
        if train["target_end"].max() >= test["issue"].min():
            raise LeakageError("a training label ends on/after a test issue")
        pred = fit_predict(train, test)
        pred = pred.assign(cutoff=c)
        out.append(pred)
    res = pd.concat(out, ignore_index=True)
    return res[res["target_end"] <= pd.Timestamp(end)]


def _sorted(df: pd.DataFrame) -> pd.DataFrame:
    df[QCOLS] = np.sort(df[QCOLS].to_numpy(), axis=1)  # never let quantiles cross
    return df


def _centre_spread(train: pd.DataFrame) -> pd.DataFrame:
    """Empirical quantiles of y minus its median per (crop, h): the spread used around point baselines."""
    q = train.groupby(["crop", "h"])["y"].quantile(list(QUANTILES)).unstack()
    q = q.sub(train.groupby(["crop", "h"])["y"].median(), axis=0)
    q.columns = [f"s{c:g}" for c in q.columns]
    return q.reset_index()


def fp_b0(train, test):
    """B0 persistence: centre 0, spread from training residuals."""
    t = test.merge(_centre_spread(train), on=["crop", "h"], how="left")
    for q in QUANTILES:
        t[f"q{q:g}"] = t[f"s{q:g}"]
    return _sorted(t.drop(columns=[c for c in t if c.startswith("s0")]))


def fp_b1(train, test):
    """B1 seasonal ratio: empirical quantiles per (crop, ISO week, h); falls back to B0 where unseen."""
    t = predict_b1(test, b1_table(train))
    b0 = fp_b0(train, test)
    for c in QCOLS:
        if len(b0) == len(t):  # same rows, same order (both are left merges on `test`)
            t[c] = t[c].fillna(pd.Series(b0[c].to_numpy(), index=t.index))
    return _sorted(t)


def fp_b2(train, test):
    """B2 last year's realised y for the same issue week, plus the B0 spread."""
    prev = train[["crop", "issue", "h", "y"]].assign(issue=lambda d: d["issue"] + pd.Timedelta(weeks=52))
    t = test.merge(prev.rename(columns={"y": "b2"}), on=["crop", "issue", "h"], how="left")
    t = t.merge(_centre_spread(train), on=["crop", "h"], how="left")
    for q in QUANTILES:
        t[f"q{q:g}"] = t["b2"] + t[f"s{q:g}"]
    return _sorted(t.drop(columns=[c for c in t if c.startswith("s0")]))


def score(pred: pd.DataFrame, by=("crop", "h")) -> pd.DataFrame:
    p = pred.dropna(subset=["y", "q0.5"])
    rows = []
    for key, g in p.groupby(list(by)):
        y = g["y"].to_numpy()
        pl = np.mean([pinball(y, g[f"q{q:g}"].to_numpy(), q).mean() for q in QUANTILES])
        rows.append(
            {
                **dict(zip(by, key if isinstance(key, tuple) else (key,), strict=True)),
                "n": len(g),
                "mae_p50": float(np.abs(y - g["q0.5"]).mean()),
                "pinball": float(pl),
                "cov_10_90": float(((y >= g["q0.1"]) & (y <= g["q0.9"])).mean()),
                "below_p10": float((y < g["q0.1"]).mean()),
                "seasons": g["issue"].dt.year.nunique(),
            }
        )
    return pd.DataFrame(rows)
