"""F17 protocol v2: development ledger R1..R5 in the pre-registered order, then R6 = shuffle test + gates on the
final spec (the last admitted trial; deterministic, so not re-trained)."""

import lightgbm  # noqa: F401  (must load before pandas/pyarrow, D73)
import json

import numpy as np
import pandas as pd

from maaru.holdsell import REPORTS
from maaru.holdsell import context_features as CF
from maaru.holdsell import evaluate as E
from maaru.holdsell import gates as G
from maaru.holdsell import run as R
from maaru.holdsell.calibrate import apply as cal_apply
from maaru.holdsell.model import PRICE, make_fp

import time

rows = R.feature_rows(refresh=True)  # frozen district weights; checked water map; CEDA arrivals if downloaded
print("feature rows", len(rows), "crops", rows["crop"].nunique(), flush=True)


def ensure_arrivals(rows):
    """R5 needs the CEDA arrivals; wait (up to 3 h) for the backfill if it is still running, then merge."""
    if set(CF.ARRIVALS) <= set(rows.columns):
        return rows
    for _ in range(180):
        if (CF.PROC / "ceda_storage.parquet").exists():
            break
        time.sleep(60)
    a = CF.arrivals_features(rows[["crop", "issue", "base_log"]].drop_duplicates(["crop", "issue"]))
    assert not a.empty, "no CEDA arrivals: R5 cannot run"
    rows = rows.merge(a, on=["crop", "issue"], how="left")
    rows.to_parquet(R.FEATURES_CACHE, index=False)
    for c in CF.ARRIVALS:
        print(f"  {c}: {rows[c].notna().mean():.0%} non-missing, crops {rows.loc[rows[c].notna(), 'crop'].nunique()}", flush=True)
    return rows


for c in CF.RAIN + CF.WATER + CF.MSP:
    print(f"  {c}: {rows[c].notna().mean():.0%} non-missing, crops {rows.loc[rows[c].notna(), 'crop'].nunique()}", flush=True)
mono = CF.MONOTONE


def pooled(sc):
    cal = sc[~sc["model"].str.endswith("_raw")]
    return float((cal["pinball"] * cal["n"]).sum() / cal["n"].sum()), cal.groupby("crop")["pinball"].mean()


feats, admitted = list(PRICE), ["price"]
final_dir, sc1 = R.model_run("R1", rows, feats, mono, "v2 price/season family")
best, best_by_crop = pooled(sc1)
for label, fam, cols in (("R2", "rain", CF.RAIN), ("R3", "water", CF.WATER), ("R4", "msp", CF.MSP),
                         ("R5", "arrivals", CF.ARRIVALS)):
    if fam == "arrivals":
        rows = ensure_arrivals(rows)
    trial = feats + cols
    out, sc = R.model_run(label, rows, trial, mono, f"v2 +{fam} family")
    p, by_crop = pooled(sc)
    common = by_crop.index.intersection(best_by_crop.index)
    share = float((by_crop[common] < best_by_crop[common]).mean())
    keep = p < best and share >= 0.5
    print(f"{label} +{fam}: pooled {p:.5f} vs {best:.5f}, better in {share:.0%} of crops -> {'KEEP' if keep else 'drop'}", flush=True)
    if keep:
        feats, best, best_by_crop, final_dir = trial, p, by_crop, out
        admitted.append(fam)

print("final spec", admitted, "->", final_dir.name, flush=True)
rng = np.random.default_rng(20261126)
base_fp = make_fp(feats, mono)


def shuffled(train, test):
    tr = train.copy()
    tr["y"] = rng.permutation(tr["y"].to_numpy())
    return base_fp(tr, test)


sh = E.score(cal_apply(E.walk_forward(rows, shuffled)))
sc_b = pd.read_csv(REPORTS / (REPORTS / "LATEST_BASELINES").read_text().strip() / "scores.csv")
b = sc_b[sc_b["model"].isin(["B0", "B1"])].groupby("model")["mae_p50"].mean().min()
shuffle_ok = bool(sh["mae_p50"].mean() >= 0.98 * b)
print(f"shuffle MAE {sh['mae_p50'].mean():.4f} vs 0.98 x best(B0,B1) {0.98 * b:.4f} -> {'collapses (good)' if shuffle_ok else 'LEAK SUSPECT'}", flush=True)
model_pred = pd.read_parquet(final_dir / "predictions.parquet").merge(
    rows[["crop", "issue", "h", "base_log", "vol13"]], on=["crop", "issue", "h"], how="left")
basel = {n: E.walk_forward(rows, fp) for n, fp in (("B0", E.fp_b0), ("B1", E.fp_b1), ("B2", E.fp_b2))}
fg = G.forecast_gates(model_pred, basel)
bt = G.decision_backtest(model_pred, basel["B1"].merge(rows[["crop", "issue", "h"]], on=["crop", "issue", "h"]),
                         G.central_costs())
bt.to_csv(final_dir / "decision_backtest.csv", index=False)
dg = G.decision_gates(bt)
if not shuffle_ok:
    fg = {k: {**v, "F1": False} for k, v in fg.items()}
status = G.write(final_dir, fg, dg)
summary = {"protocol": "v2", "admitted_families": admitted, "features": feats, "shuffle_ok": shuffle_ok,
           "shuffle_mae": float(sh["mae_p50"].mean()),
           "enabled": {c: [h for h, s in v.items() if s == "enabled"] for c, v in status.items()}}
(final_dir / "summary.json").write_text(json.dumps(summary, indent=1), "utf-8")
print(json.dumps(summary, indent=1), flush=True)
print("FINAL_RUN", final_dir.name, flush=True)
