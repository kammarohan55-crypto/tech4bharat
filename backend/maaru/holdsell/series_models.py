"""Protocol v3 series candidates: AutoETS (V3), Chronos-2 (V4) and TimesFM 2.5 (V5), on the KMV weekly index.
Each is a `fit_predict(train, test)` for evaluate.walk_forward. It ignores `train` (these models do not learn
from our labels) and forecasts every test issue t from the index history up to the week starting t-7 (the week
that ends Sunday t-1), so nothing after the issue is seen. Only first-Monday issues are forecast (protocol
v3). Window rule: the weekly forecast step k covers the week starting t-7+7k; a sale window's quantile is the
median of that quantile over the window's weeks; y-hat = that value - base_log. Quantiles are sorted (no
crossing). Foundation-model weights are revision-pinned in data/raw/models and listed in the manifest (S26,
S27)."""

from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from maaru.config import REPO_ROOT
from maaru.holdsell import INDEX
from maaru.holdsell.targets import QUANTILES

HORIZON_WEEKS = 48  # covers the 9-month research window end
CHRONOS_DIR = REPO_ROOT / "data/raw/models/chronos-2/29ec3766d36d6f73f0696f85560a422f50e8498c"
TIMESFM_DIR = REPO_ROOT / "data/raw/models/timesfm-2.5/1d952420fba87f3c6dee4f240de0f1a0fbc790e3"
QCOLS = [f"q{q:g}" for q in QUANTILES]


@lru_cache(maxsize=1)
def _index() -> dict[str, pd.Series]:
    idx = pd.read_parquet(INDEX)
    return {c: g.set_index("week")["log_index"].asfreq("W-MON") for c, g in idx.groupby("crop")}


def context(crop: str, issue: pd.Timestamp, max_len: int) -> pd.Series:
    s = _index().get(crop)
    if s is None:
        return pd.Series(dtype=float)
    s = s.loc[: issue - pd.Timedelta(days=7)]
    s = s.loc[s.first_valid_index() :] if s.first_valid_index() is not None else s.iloc[:0]
    return s.iloc[-max_len:]


def _window_rows(test: pd.DataFrame, paths: dict[tuple, np.ndarray]) -> pd.DataFrame:
    """paths[(crop, issue)] = (HORIZON_WEEKS, 5) weekly log-index quantiles; step 1 = week starting t."""
    out = test.copy()
    vals = np.full((len(out), len(QCOLS)), np.nan)
    for i, r in enumerate(out.itertuples(index=False)):
        p = paths.get((r.crop, r.issue))
        if p is None:
            continue
        steps = (
            pd.Timestamp(r.issue) - pd.Timedelta(days=7) + pd.to_timedelta(7 * np.arange(1, len(p) + 1), "D")
        )
        m = (steps >= r.window_start) & (steps <= r.target_end)
        if m.any():
            vals[i] = np.median(p[m], axis=0) - r.base_log
    out[QCOLS] = np.sort(vals, axis=1)
    return out


def _first_mondays(test: pd.DataFrame) -> pd.DataFrame:
    return test[test["issue"].dt.day <= 7]


# ---- V3 AutoETS (statsforecast, Apache-2.0) ----
def ets_fp(train: pd.DataFrame, test: pd.DataFrame, *, first_monday_only: bool = True) -> pd.DataFrame:
    from statsforecast.models import AutoETS

    test = _first_mondays(test) if first_monday_only else test
    paths = {}
    for crop, t in test[["crop", "issue"]].drop_duplicates().itertuples(index=False):
        s = context(crop, t, 520)
        y = (
            s.interpolate(limit_area="inside").dropna().to_numpy()
        )  # model input only; the target is untouched
        if len(y) < 60:
            continue
        model = AutoETS(season_length=52 if len(y) >= 2 * 52 + 4 else 1)
        try:
            f = model.forecast(y=y, h=HORIZON_WEEKS, level=[50, 80])
        except Exception:  # noqa: BLE001 - a failed fit leaves this issue unforecast (reported as missing)
            continue
        paths[(crop, t)] = np.column_stack([f["lo-80"], f["lo-50"], f["mean"], f["hi-50"], f["hi-80"]])
    return _window_rows(test, paths)


# ---- V4 Chronos-2 (S26) ----
@lru_cache(maxsize=1)
def _chronos():
    import torch
    from chronos import Chronos2Pipeline

    torch.manual_seed(20261126)
    return Chronos2Pipeline.from_pretrained(str(CHRONOS_DIR), device_map="cpu")


def chronos_fp(train: pd.DataFrame, test: pd.DataFrame, *, first_monday_only: bool = True) -> pd.DataFrame:
    import torch

    test = _first_mondays(test) if first_monday_only else test
    keys = [k for k in test[["crop", "issue"]].drop_duplicates().itertuples(index=False)]
    ctx, meta = [], []
    for crop, t in keys:
        s = context(crop, t, 1024)
        if s.notna().sum() >= 60:
            ctx.append(torch.tensor(s.to_numpy(), dtype=torch.float32))
            meta.append((crop, t))
    paths = {}
    if ctx:
        qs, _ = _chronos().predict_quantiles(
            ctx, prediction_length=HORIZON_WEEKS, quantile_levels=list(QUANTILES)
        )
        for k, q in zip(meta, qs, strict=True):
            q = q.squeeze(0).numpy() if q.ndim == 3 else q.numpy()
            paths[k] = q
    return _window_rows(test, paths)


# ---- V5 TimesFM 2.5 (S27) ----
@lru_cache(maxsize=1)
def _timesfm():
    return load_timesfm()


def load_timesfm(*, backcast=False):
    import timesfm

    m = timesfm.TimesFM_2p5_200M_torch(torch_compile=False)
    m.load_checkpoint(str(TIMESFM_DIR))
    m.compile(
        timesfm.ForecastConfig(
            max_context=1024,
            max_horizon=64,
            normalize_inputs=True,
            use_continuous_quantile_head=True,
            fix_quantile_crossing=True,
            per_core_batch_size=32,
            return_backcast=backcast,
        )
    )
    return m


def timesfm_fp(train: pd.DataFrame, test: pd.DataFrame, *, first_monday_only: bool = True) -> pd.DataFrame:
    test = _first_mondays(test) if first_monday_only else test
    keys = [k for k in test[["crop", "issue"]].drop_duplicates().itertuples(index=False)]
    ctx, meta = [], []
    for crop, t in keys:
        s = context(crop, t, 1024)
        if s.notna().sum() >= 60:
            ctx.append(s.to_numpy(dtype=float))
            meta.append((crop, t))
    paths = {}
    if ctx:
        _, q = _timesfm().forecast(horizon=HORIZON_WEEKS, inputs=ctx)
        # q[..., 0] is the mean, 1..9 the deciles 0.1..0.9; quartiles are the mean of the neighbouring deciles
        for k, qq in zip(meta, q, strict=True):
            paths[k] = np.column_stack(
                [qq[:, 1], (qq[:, 2] + qq[:, 3]) / 2, qq[:, 5], (qq[:, 7] + qq[:, 8]) / 2, qq[:, 9]]
            )
    return _window_rows(test, paths)
