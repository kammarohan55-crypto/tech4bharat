"""P4 glut early warning (F4): P(modal price falls >= drop_threshold within horizon days), walk-forward.

Label for a row with as_of D-1: the minimum modal price over (as_of, as_of + horizon] is <= (1 - threshold)
x the last known price. Monthly retraining; training rows need their whole label window before the cutoff
(purge). Same features as the forecaster (prices + S1 arrivals, all dated <= as_of).
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import brier_score_loss, precision_recall_curve, roc_auc_score

from maaru.backtest.baselines import PRICES, RunConfig, price_matrix
from maaru.backtest.provenance import write_provenance
from maaru.config import REPO_ROOT, get_assumption
from maaru.forecast.quantile import FEATURES, FcConfig, arrivals_matrix, build_rows

GLUT_FEATURES = [f for f in FEATURES if f != "horizon"]


def label_rows(prices: pd.DataFrame, cfg: FcConfig, arrivals: pd.DataFrame) -> pd.DataFrame:
    thr = float(get_assumption("glut_warning.drop_threshold_pct").value) / 100
    hz = int(get_assumption("glut_warning.horizon_days").value)
    rows = build_rows(prices, (1,), cfg.train_start, cfg.test_end, arrivals)
    cal = prices.asfreq("D")
    fwd_min = cal[::-1].rolling(hz, min_periods=1).min()[::-1].shift(-1)  # min over (d, d+hz]
    rows["fwd_min"] = [
        fwd_min.at[d, m] if d in fwd_min.index else np.nan
        for d, m in zip(rows["as_of"], rows["market"], strict=True)
    ]
    rows = rows.dropna(subset=["fwd_min", "target"])
    rows["glut"] = (rows["fwd_min"] <= (1 - thr) * rows["last"]).astype(int)
    rows["label_end"] = rows["as_of"] + pd.Timedelta(days=hz)
    return rows


def run(cfg: FcConfig | None = None) -> Path:
    cfg = cfg or FcConfig()
    rc = RunConfig()
    cov = pd.read_csv(sorted((REPO_ROOT / "reports" / "data").glob("coverage_*.csv"))[-1])
    markets = sorted(set(cov[(cov["commodity"] == rc.crop) & cov["eligible"]]["market"]))
    prices, _ = price_matrix(rc, markets)
    rows = label_rows(prices.loc[: pd.Timestamp(cfg.test_end)], cfg, arrivals_matrix(rc.crop, markets))
    preds = []
    for mth in pd.period_range(cfg.test_start, cfg.test_end, freq="M"):
        cutoff = mth.start_time
        train = rows[rows["label_end"] < cutoff]
        test = rows[(rows["as_of"] >= cutoff) & (rows["as_of"] <= mth.end_time)]
        if train.empty or test.empty or train["glut"].nunique() < 2:
            continue
        assert train["label_end"].max() < cutoff, "leakage: label window crosses the cutoff"
        # Leak-free calibration: classifier on the earlier 80% of the training window, isotonic map fitted on
        # its predictions for the latest 20% (all before the cutoff); both applied to the test month.
        split = train["as_of"].quantile(0.8)
        head, tail = train[train["label_end"] < split], train[train["as_of"] >= split]
        if head["glut"].nunique() < 2 or tail["glut"].nunique() < 2:
            continue
        clf = lgb.LGBMClassifier(
            n_estimators=300, learning_rate=0.05, num_leaves=31, random_state=cfg.seed, verbose=-1
        )
        clf.fit(head[GLUT_FEATURES], head["glut"], categorical_feature=["market_code"])
        iso = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1)
        iso.fit(clf.predict_proba(tail[GLUT_FEATURES])[:, 1], tail["glut"])
        p = test[["market", "as_of", "glut"]].copy()
        p["prob_raw"] = clf.predict_proba(test[GLUT_FEATURES])[:, 1]
        p["prob"] = iso.predict(p["prob_raw"])
        preds.append(p)
    out_df = pd.concat(preds, ignore_index=True)
    prec, rec, _ = precision_recall_curve(out_df["glut"], out_df["prob"])
    ok = rec >= 0.70
    res = {"n": int(len(out_df)), "glut_rate": round(float(out_df["glut"].mean()), 4),
           "auc": round(float(roc_auc_score(out_df["glut"], out_df["prob"])), 4),
           "brier": round(float(brier_score_loss(out_df["glut"], out_df["prob"])), 4),
           "brier_uncalibrated": round(float(brier_score_loss(out_df["glut"], out_df["prob_raw"])), 4),
           "calibration": "isotonic on the latest 20% of each training window (before the cutoff)",
           "brier_climatology": round(float(np.mean((out_df["glut"] - out_df["glut"].mean()) ** 2)), 4),
           "precision_at_recall_70": round(float(prec[ok].max()), 4) if ok.any() else None,
           "period": [cfg.test_start, cfg.test_end], "markets": markets}  # fmt: skip
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "_tomato_glut"
    out = REPO_ROOT / "reports" / "forecast" / run_id
    out.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(out / "glut_predictions.csv", index=False)
    (out / "metrics.json").write_text(json.dumps(res, indent=2), "utf-8")
    write_provenance(out, {"glut": res["calibration"], "period": res["period"]},
                     [PRICES, REPO_ROOT / "data" / "processed" / "arrivals_s1.parquet"])  # fmt: skip
    return out
