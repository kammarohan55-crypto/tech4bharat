"""Pooled LightGBM quantile model (F17 protocol §5-§6), fixed settings, monotone priors per family.

Features are computed from data dated <= the week ending t-1 (index) or with available_at <= t (context).
The B1 seasonal median is refitted inside each walk-forward fold from that fold's training rows only.
"""

from __future__ import annotations

import lightgbm as lgb
import numpy as np
import pandas as pd

from maaru.data.crops import storage_crops
from maaru.holdsell.targets import QUANTILES, b1_loo_median, b1_table, predict_b1

PARAMS = dict(
    objective="quantile",
    num_leaves=15,
    min_data_in_leaf=200,
    learning_rate=0.03,
    n_estimators=400,
    random_state=20261126,
    verbose=-1,
    n_jobs=-1,
)
PRICE = [
    "pos52",
    "ret4",
    "ret13",
    "ret26",
    "vol13",
    "yoy",
    "h",
    "isow_sin",
    "isow_cos",
    "crop_code",
    "b1_q50",
]
# family -> (features, monotone direction on y): pre-registered in protocol §5
FAMILIES: dict[str, tuple[list[str], int]] = {"price": (PRICE, 0)}


def crop_codes() -> dict[str, int]:
    return {c["key"]: i for i, c in enumerate(storage_crops())}


def add_price_features(rows: pd.DataFrame, index: pd.DataFrame) -> pd.DataFrame:
    """Index-derived features at issue t, using index weeks up to t-1 week only."""
    feats = []
    for crop, g in index.groupby("crop"):
        s = g.set_index("week")["log_index"].asfreq("W-MON")
        f = pd.DataFrame(index=s.index)
        f["pos52"] = s - s.rolling(52, min_periods=26).median()
        for k in (4, 13, 26):
            f[f"ret{k}"] = s - s.shift(k)
        f["vol13"] = s.diff().rolling(13, min_periods=8).std()
        f["yoy"] = s - s.shift(52)
        f["crop"] = crop
        f["issue"] = f.index + pd.Timedelta(days=7)  # the week ending t-1 belongs to issue t
        feats.append(f.reset_index(drop=True))
    F = pd.concat(feats, ignore_index=True)
    out = rows.merge(F, on=["crop", "issue"], how="left")
    w = out["issue"].dt.isocalendar().week.astype(int)
    out["isow_sin"], out["isow_cos"] = np.sin(2 * np.pi * w / 52.18), np.cos(2 * np.pi * w / 52.18)
    out["crop_code"] = out["crop"].map(crop_codes())
    return out


def with_b1(train: pd.DataFrame, test: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """b1_q50 feature: test rows get the training table's median; training rows get the leave-one-year-out
    median, so no row's own outcome is inside its feature (protocol v2)."""
    tab = b1_table(train)
    te = predict_b1(test, tab).rename(columns={"q0.5": "b1_q50"})
    tr = train.assign(b1_q50=b1_loo_median(train).to_numpy())
    return tr, te


def make_fp(features: list[str], monotone: dict[str, int] | None = None):
    """A fit_predict(train, test) for evaluate.walk_forward with the given feature list."""
    # Protocol v1.1 (D74): LightGBM's quantile objective does not support monotone constraints, so the priors
    # are NOT used in training; they are applied in the explanation filter (protocol §9) instead.

    def fp(train: pd.DataFrame, test: pd.DataFrame) -> pd.DataFrame:
        tr, te = with_b1(train, test)
        out = test.copy()
        preds = []
        for q in QUANTILES:
            m = lgb.LGBMRegressor(alpha=q, **PARAMS)
            m.fit(tr[features], tr["y"], categorical_feature=["crop_code"])
            preds.append(m.predict(te[features]))
        P = np.sort(np.column_stack(preds), axis=1)  # never let quantiles cross
        for j, q in enumerate(QUANTILES):
            out[f"q{q:g}"] = P[:, j]
        return out

    return fp
