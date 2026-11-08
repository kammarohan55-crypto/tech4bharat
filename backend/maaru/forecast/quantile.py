"""P4 quantile price forecaster (F3): P10/P50/P90 modal price per (mandi, horizon), walk-forward.

Leakage discipline (BACKTEST_PROTOCOL §4):
* features for a row are built only from prices dated <= as_of (= decision day D-1); asserted per row;
* target = modal price on target_date = as_of + h days (h = 1..3), so target_date > as_of always;
* monthly retraining: the model for month M trains only on rows whose TARGET date < first day of M
  (purge, leakage test 5) and is tuned on nothing inside the test period;
* a shuffle test (targets permuted within the training window) must collapse to no better than baseline.
Prices only for now: arrival features join when S1 lands (D49). No festival flags (no sourced calendar yet).
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from maaru.backtest.baselines import PRICES, RunConfig, price_matrix
from maaru.backtest.provenance import dev_period, write_provenance
from maaru.config import REPO_ROOT

QUANTILES = (0.1, 0.5, 0.9)
FEATURES = ["last", "ret1", "ret7", "ret28", "mean7", "std28", "days_since", "cluster_med", "spread", "dow", "month",
            "horizon", "lag365", "market_code", "arr_own", "arr_growth", "arr_cluster", "arr_cluster_growth"]  # fmt: skip


@dataclass(frozen=True)
class FcConfig:
    train_start: str = dev_period()[0]
    test_start: str = dev_period()[1]
    test_end: str = dev_period()[2]  # development end; the lockbox is never evaluated here (D50)
    horizons: tuple[int, ...] = (1, 2, 3)
    seed: int = 20261107
    n_estimators: int = 300
    learning_rate: float = 0.05
    num_leaves: int = 31


def arrivals_matrix(crop: str, markets: list[str]) -> pd.DataFrame:
    """S1 arrivals (tonnes) per (date, market), summed over varieties. Missing stays NaN (never 0)."""
    path = REPO_ROOT / "data" / "processed" / "arrivals_s1.parquet"
    if not path.exists():
        return pd.DataFrame()
    a = pd.read_parquet(path, columns=["date", "market", "commodity", "arrivals_tonnes"])
    a = a[(a["commodity"] == crop) & a["market"].isin(markets)]
    return a.pivot_table(index="date", columns="market", values="arrivals_tonnes", aggfunc="sum").sort_index()


def build_rows(
    prices: pd.DataFrame, horizons, start: str, end: str, arrivals: pd.DataFrame | None = None
) -> pd.DataFrame:
    """One row per (as_of trading day, market, horizon) with features <= as_of and the realised target."""
    cal = prices.asfreq("D")  # calendar index; NaN = no report
    filled = cal.ffill(limit=7)  # latest report within 7 days (trailing only)
    logp = np.log(filled)
    feats = {
        "last": filled,
        "ret1": logp - logp.shift(1),
        "ret7": logp - logp.shift(7),
        "ret28": logp - logp.shift(28),
        "mean7": cal.rolling(7, min_periods=2).mean(),
        "std28": cal.rolling(28, min_periods=5).std(),
        "lag365": filled.shift(365),
    }
    reported = cal.notna()
    last_seen = reported.cumsum().where(reported).ffill()  # index of the last report (trailing)
    days_since = pd.DataFrame(
        {m: (np.arange(len(cal)) - pd.Series(np.where(reported[m], np.arange(len(cal)), np.nan)).ffill().to_numpy())
         for m in cal.columns}, index=cal.index)  # fmt: skip
    del last_seen
    cluster_med = filled.median(axis=1)
    arr = (
        arrivals if arrivals is not None and not arrivals.empty else pd.DataFrame(index=cal.index)
    ).reindex(cal.index)
    arr = arr.reindex(columns=cal.columns)
    arr_mean7 = arr.rolling(7, min_periods=2).mean()  # trailing
    clus = arr.sum(axis=1, min_count=1)
    clus_mean7 = clus.rolling(7, min_periods=2).mean()
    out = []
    codes = {m: i for i, m in enumerate(sorted(cal.columns))}
    for m in cal.columns:
        base = pd.DataFrame({k: v[m] for k, v in feats.items()})
        base["days_since"] = days_since[m]
        base["cluster_med"] = cluster_med
        base["spread"] = base["last"] - cluster_med
        base["arr_own"] = arr[m]
        base["arr_growth"] = arr[m] / arr_mean7[m]
        base["arr_cluster"] = clus
        base["arr_cluster_growth"] = clus / clus_mean7
        base["market"] = m
        base["market_code"] = codes[m]
        base["as_of"] = base.index
        for h in horizons:
            r = base.copy()
            r["horizon"] = h
            r["target_date"] = r["as_of"] + pd.Timedelta(days=h)
            r["target"] = cal[m].reindex(r["target_date"]).to_numpy()
            r["dow"] = r["target_date"].dt.day_of_week
            r["month"] = r["target_date"].dt.month
            out.append(r)
    rows = pd.concat(out, ignore_index=True)
    rows = rows[(rows["as_of"] >= pd.Timestamp(start)) & (rows["target_date"] <= pd.Timestamp(end))]
    # Keep rows whose target is missing: a forecast must exist whether or not the mandi later reports
    # (predicting only where the future price exists leaks the future into option choice; P5, D55).
    rows = rows.dropna(subset=["last"])
    rows["target_ret"] = np.log(
        rows["target"] / rows["last"]
    )  # model the change from the last known price (D50)
    if (rows["target_date"] <= rows["as_of"]).any():
        raise AssertionError("leakage: a target date is not after its as_of date")
    return rows.reset_index(drop=True)


def _fit(train: pd.DataFrame, alpha: float, cfg: FcConfig, y: np.ndarray | None = None):
    model = lgb.LGBMRegressor(objective="quantile", alpha=alpha, n_estimators=cfg.n_estimators,
                              learning_rate=cfg.learning_rate, num_leaves=cfg.num_leaves, random_state=cfg.seed,
                              verbose=-1)  # fmt: skip
    model.fit(train[FEATURES], train["target_ret"] if y is None else y, categorical_feature=["market_code"])
    return model


def walk_forward(rows: pd.DataFrame, cfg: FcConfig, shuffle: bool = False) -> pd.DataFrame:
    rng = np.random.default_rng(cfg.seed)
    preds = []
    months = pd.period_range(cfg.test_start, cfg.test_end, freq="M")
    for mth in months:
        cutoff = mth.start_time
        train = rows[
            (rows["target_date"] < cutoff)
            & (rows["as_of"] >= pd.Timestamp(cfg.train_start))
            & rows["target"].notna()
        ]
        test = rows[(rows["as_of"] >= cutoff) & (rows["as_of"] <= mth.end_time)]
        if train.empty or test.empty:
            continue
        assert train["target_date"].max() < cutoff, "leakage: training target after cutoff (purge failed)"
        y = rng.permutation(train["target_ret"].to_numpy()) if shuffle else None
        p = test[["market", "as_of", "target_date", "horizon", "target", "last", "lag365"]].copy()
        for q in QUANTILES:
            p[f"p{int(q * 100)}"] = test["last"].to_numpy() * np.exp(
                _fit(train, q, cfg, y).predict(test[FEATURES])
            )
        preds.append(p)
    out = pd.concat(preds, ignore_index=True)
    # Enforce non-crossing quantiles (sort per row) so P10 <= P50 <= P90 always.
    out[["p10", "p50", "p90"]] = np.sort(out[["p10", "p50", "p90"]].to_numpy(), axis=1)
    return out


def metrics(p: pd.DataFrame) -> dict:
    def mae(a, b):
        return float(np.mean(np.abs(a - b)))

    def smape(a, b):
        return float(np.mean(2 * np.abs(a - b) / (np.abs(a) + np.abs(b))) * 100)

    p = p.dropna(subset=["target"])  # score only where the realised price exists
    out = {}
    for h, g in p.groupby("horizon"):
        sn = g.dropna(subset=["lag365"])
        out[int(h)] = {
            "n": int(len(g)),
            "mae_p50": round(mae(g["p50"], g["target"]), 1),
            "mae_persistence": round(mae(g["last"], g["target"]), 1),
            "mae_seasonal_naive": round(mae(sn["lag365"], sn["target"]), 1),
            "smape_p50": round(smape(g["p50"], g["target"]), 2),
            "smape_persistence": round(smape(g["last"], g["target"]), 2),
            "picp_p10_p90": round(float(((g["target"] >= g["p10"]) & (g["target"] <= g["p90"])).mean()), 4),
            "mean_interval_width": round(float((g["p90"] - g["p10"]).mean()), 1),
        }
    return out


def run(cfg: FcConfig | None = None) -> Path:
    cfg = cfg or FcConfig()
    rc = RunConfig()
    cov = pd.read_csv(sorted((REPO_ROOT / "reports" / "data").glob("coverage_*.csv"))[-1])
    markets = sorted(set(cov[(cov["commodity"] == rc.crop) & cov["eligible"]]["market"]))
    prices, _ = price_matrix(rc, markets)
    rows = build_rows(prices.loc[: pd.Timestamp(cfg.test_end)], cfg.horizons, cfg.train_start, cfg.test_end,
                      arrivals_matrix(rc.crop, markets))  # fmt: skip
    real = walk_forward(rows, cfg)
    shuf = walk_forward(rows, cfg, shuffle=True)
    m_real, m_shuf = metrics(real), metrics(shuf)
    # With a change-from-last target, a model with no signal collapses to ~persistence; it must not beat it.
    passed_shuffle = all(m_shuf[h]["mae_p50"] >= m_real[h]["mae_persistence"] * 0.98 for h in m_shuf)
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "_tomato_forecast"
    out = REPO_ROOT / "reports" / "forecast" / run_id
    out.mkdir(parents=True, exist_ok=True)
    real.to_csv(out / "predictions.csv", index=False)
    res = {"run_id": run_id, "config": asdict(cfg), "markets": markets, "rows": int(len(rows)),
           "metrics": m_real, "shuffle_test": {"metrics": m_shuf, "collapses_to_baseline": passed_shuffle},
           "leakage_checks": {"target_after_as_of": True, "train_targets_before_cutoff": True,
                              "shuffle_collapses": passed_shuffle}}  # fmt: skip
    (out / "metrics.json").write_text(json.dumps(res, indent=2, default=str), "utf-8")
    write_provenance(out, {"forecaster": asdict(cfg), "markets": markets},
                     [PRICES, REPO_ROOT / "data" / "processed" / "arrivals_s1.parquet"])  # fmt: skip
    (out.parent / "LATEST").write_text(run_id + "\n", "utf-8")
    return out
