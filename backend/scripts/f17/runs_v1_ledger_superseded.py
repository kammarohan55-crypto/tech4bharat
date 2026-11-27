"""F17 development runs per the pre-registered protocol (ledger <= 6 runs), then gates and the first release."""

import lightgbm  # noqa: F401  (must load before pandas/pyarrow, D73)
import json

import numpy as np
import pandas as pd

from maaru.holdsell import REPORTS
from maaru.holdsell import context_features as CF
from maaru.holdsell import evaluate as E
from maaru.holdsell import gates as G
from maaru.holdsell import run as R
from maaru.holdsell.model import PRICE, make_fp

rows = R.feature_rows()  # cached from the first pass
print("feature rows", len(rows), "crops", rows["crop"].nunique(), flush=True)

out_b, sc_b = R.baselines()
print(sc_b.groupby("model")[["mae_p50", "pinball"]].mean().to_string(), flush=True)
br, yearly = R.base_rates(rows)
br.to_csv(out_b / "base_rates.csv", index=False)
yearly.to_csv(out_b / "base_rates_by_year.csv", index=False)

water_ok = bool(__import__("yaml").safe_load(open(R.REPORTS.parents[1] / "config" / "reservoir_command.yaml", encoding="utf-8"))["human_checked"])
mono = CF.MONOTONE


def pooled(sc):
    s = sc[sc["model"] == sc["model"].iloc[-1]] if False else sc
    cal = s[~s["model"].str.endswith("_raw")]
    return float((cal["pinball"] * cal["n"]).sum() / cal["n"].sum()), cal.groupby("crop")["pinball"].mean()


feats = list(PRICE)
_, sc1 = R.model_run("R1", rows, feats, mono, "price/season family")
best, best_by_crop = pooled(sc1)
plan = [("R2", "rain", CF.RAIN), ("R4", "msp", CF.MSP)]
if water_ok:
    plan.insert(1, ("R3", "water", CF.WATER))
admitted = ["price"]
for label, fam, cols in plan:
    trial = feats + cols
    _, sc = R.model_run(label, rows, trial, mono, f"+{fam} family")
    p, by_crop = pooled(sc)
    common = by_crop.index.intersection(best_by_crop.index)
    better_share = float((by_crop[common] < best_by_crop[common]).mean())
    keep = p < best and better_share >= 0.5
    print(f"{label} +{fam}: pooled {p:.5f} vs {best:.5f}, better in {better_share:.0%} of crops -> {'KEEP' if keep else 'drop'}", flush=True)
    if keep:
        feats, best, best_by_crop = trial, p, by_crop
        admitted.append(fam)

# R6: frozen final spec (re-run as the record) + shuffle test
final_dir, final_sc = R.model_run("R6_final", rows, feats, mono, f"final spec: {admitted}")
from maaru.holdsell.calibrate import apply as cal_apply

rng = np.random.default_rng(20261126)
base_fp = make_fp(feats, mono)


def shuffled(train, test):
    tr = train.copy()
    tr["y"] = rng.permutation(tr["y"].to_numpy())
    return base_fp(tr, test)


sh = E.score(cal_apply(E.walk_forward(rows, shuffled)))
b = sc_b[sc_b["model"].isin(["B0", "B1"])].groupby("model")["mae_p50"].mean().min()
shuffle_ok = bool(sh["mae_p50"].mean() >= 0.98 * b)
print(f"shuffle MAE {sh['mae_p50'].mean():.4f} vs 0.98 x best(B0,B1) {0.98 * b:.4f} -> {'collapses (good)' if shuffle_ok else 'LEAK SUSPECT'}", flush=True)

model_pred = pd.read_parquet(final_dir / "predictions.parquet").merge(
    rows[["crop", "issue", "h", "base_log", "vol13"]], on=["crop", "issue", "h"], how="left")
basel = {}
for name, fp in (("B0", E.fp_b0), ("B1", E.fp_b1), ("B2", E.fp_b2)):
    basel[name] = E.walk_forward(rows, fp)
fg = G.forecast_gates(model_pred, basel)
bt = G.decision_backtest(model_pred, basel["B1"].merge(rows[["crop", "issue", "h"]], on=["crop", "issue", "h"]), G.central_costs())
bt.to_csv(final_dir / "decision_backtest.csv", index=False)
dg = G.decision_gates(bt)
if not shuffle_ok:
    fg = {k: {**v, "F1": False} for k, v in fg.items()}
status = G.write(final_dir, fg, dg)
summary = {"admitted_families": admitted, "features": feats, "shuffle_ok": shuffle_ok,
           "enabled": {c: [h for h, s in v.items() if s == "enabled"] for c, v in status.items()}}
(final_dir / "summary.json").write_text(json.dumps(summary, indent=1), "utf-8")
print(json.dumps(summary, indent=1), flush=True)
print("FINAL_RUN", final_dir.name, flush=True)
