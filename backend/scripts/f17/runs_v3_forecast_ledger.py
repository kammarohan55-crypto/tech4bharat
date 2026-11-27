"""F17 protocol v3, part A: forecast ledger V1-V6 on the KMV index, final-spec choice, shuffle test, forecast gates.
Part B (decision backtest with crop-specific storage costs) runs separately once those sourced values exist."""

import lightgbm  # noqa: F401  (must load before pandas/pyarrow, D73)
import json

import numpy as np
import pandas as pd

from maaru.holdsell import REPORTS
from maaru.holdsell import context_features as CF
from maaru.holdsell import ensemble as EN
from maaru.holdsell import evaluate as E
from maaru.holdsell import gates as G
from maaru.holdsell import run as R
from maaru.holdsell import series_models as S
from maaru.holdsell.calibrate import apply as cal_apply
from maaru.holdsell.model import PRICE, make_fp

rows = R.feature_rows(refresh=True)
print("v3 feature rows", len(rows), "crops", rows["crop"].nunique(), flush=True)
for c in CF.MSP + CF.KMV_ARRIVALS:
    print(f"  {c}: {rows[c].notna().mean():.0%} non-missing, crops {rows.loc[rows[c].notna(), 'crop'].nunique()}", flush=True)

out_b, sc_b = R.baselines()
basel = {n: E.walk_forward(rows, fp) for n, fp in (("B0", E.fp_b0), ("B1", E.fp_b1), ("B2", E.fp_b2))}
fmb = {n: E.score(R.first_mondays(p)).assign(model=n) for n, p in basel.items()}
pd.concat(fmb.values()).to_csv(out_b / "scores_first_monday.csv", index=False)
pooled = lambda s: float((s["pinball"] * s["n"]).sum() / s["n"].sum())  # noqa: E731
b_fm = {n: pooled(s) for n, s in fmb.items()}
print("baselines first-Monday pooled pinball:", {k: round(v, 5) for k, v in b_fm.items()}, flush=True)
mono = CF.MONOTONE


def cal_pooled(sc, label):
    cal = sc[sc["model"] == label]
    return pooled(cal), cal.groupby("crop")["pinball"].mean()


# V1 / V2: LightGBM (all weekly issues for training), family rule for KMV arrivals
v1 = list(PRICE) + CF.MSP
d1, sc1 = R.model_run("V1", rows, v1, mono, "v3 LightGBM: price + season + MSP")
p1, c1 = cal_pooled(sc1, "V1")
d2, sc2 = R.model_run("V2", rows, v1 + CF.KMV_ARRIVALS, mono, "v3 LightGBM + KMV arrivals")
p2, c2 = cal_pooled(sc2, "V2")
common = c2.index.intersection(c1.index)
share = float((c2[common] < c1[common]).mean())
keep_arr = p2 < p1 and share >= 0.5
print(f"V2 +KMV arrivals: {p2:.5f} vs {p1:.5f}, better in {share:.0%} of crops -> {'KEEP' if keep_arr else 'drop'}", flush=True)
lgb_dir, lgb_feats = (d2, v1 + CF.KMV_ARRIVALS) if keep_arr else (d1, v1)

# V3-V5: series models on first-Monday issues (they ignore our labels)
comps = {"lgbm": R.first_mondays(pd.read_parquet(lgb_dir / "predictions_raw.parquet"))}
for label, name, fp, note in (
    ("V3", "ets", S.ets_fp, "AutoETS(52) per crop, statsforecast 2.1.1"),
    ("V4", "chronos2", S.chronos_fp, "Chronos-2 zero-shot, revision 29ec376 (dev score may be optimistic)"),
    ("V5", "timesfm", S.timesfm_fp, "TimesFM 2.5 zero-shot, revision 1d95242 (dev score may be optimistic)"),
):
    raw = E.walk_forward(rows, fp).dropna(subset=E.QCOLS)
    d, _ = R.record_run(label, raw, [name], {}, note)
    comps[name] = raw

# V6: ensemble of the admitted LightGBM + V3 + V4 + V5
ens, w = EN.combine(comps)
d6, _ = R.record_run("V6", ens, list(comps), {}, "ensemble: weights 1/trailing-3y pinball per h")
w.to_csv(d6 / "ensemble_weights.csv", index=False)
last_w = w[w["cutoff"] == w["cutoff"].max()].pivot_table(index="h", columns="component", values="weight")
print("latest ensemble weights by horizon:\n" + last_w.round(3).to_string(), flush=True)

# final spec: lowest first-Monday pooled pinball (calibrated), must beat B0
led = pd.read_csv(R.LEDGER)
cand = led[led["label"].isin(["V1" if not keep_arr else "V2", "V3", "V4", "V5", "V6"])]
best = cand.sort_values("pooled_pinball_first_monday").iloc[0]
print(cand[["label", "pooled_pinball_first_monday", "rows_first_monday", "note"]].to_string(index=False), flush=True)
final_dir = REPORTS / best["run_id"]
beats_b0 = best["pooled_pinball_first_monday"] < b_fm["B0"]
print(f"final spec {best['label']} ({best['pooled_pinball_first_monday']:.5f}) vs B0 {b_fm['B0']:.5f} -> "
      f"{'beats B0' if beats_b0 else 'does NOT beat B0'}", flush=True)

# shuffle test on the LightGBM component (the only one trained on our labels)
rng = np.random.default_rng(20261126)
base_fp = make_fp(lgb_feats, mono)


def shuffled(train, test):
    tr = train.copy()
    tr["y"] = rng.permutation(tr["y"].to_numpy())
    return base_fp(tr, test)


sh = E.score(cal_apply(E.walk_forward(rows, shuffled)))
b0_mae = sc_b[sc_b["model"] == "B0"]["mae_p50"].mean()
shuffle_ok = bool(sh["mae_p50"].mean() >= 0.98 * b0_mae)
print(f"shuffle MAE {sh['mae_p50'].mean():.4f} vs 0.98 x B0 {0.98 * b0_mae:.4f} -> "
      f"{'collapses (good)' if shuffle_ok else 'LEAK SUSPECT'}", flush=True)

# forecast gates on the final spec vs baselines, same first-Monday rows
model_pred = pd.read_parquet(final_dir / "predictions.parquet").merge(
    rows[["crop", "issue", "h", "base_log", "vol13"]], on=["crop", "issue", "h"], how="left")
fg = G.forecast_gates(R.first_mondays(model_pred), {n: R.first_mondays(p) for n, p in basel.items()})
if not shuffle_ok or not beats_b0:
    fg = {k: {**v, "F1": False} for k, v in fg.items()}
pd.DataFrame([{"crop": c, "h": h, **r} for (c, h), r in fg.items()]).to_csv(final_dir / "forecast_gates.csv", index=False)
f1 = sum(r["F1"] for r in fg.values()); f2 = sum(r["F2"] for r in fg.values())
summary = {"protocol": "v3", "final": best["label"], "final_run": best["run_id"], "kmv_arrivals_admitted": keep_arr,
           "lgbm_features": lgb_feats, "shuffle_ok": shuffle_ok, "beats_b0": bool(beats_b0),
           "F1_pass": int(f1), "F2_pass": int(f2), "slices": len(fg),
           "baselines_first_monday": b_fm}
(final_dir / "summary_forecast.json").write_text(json.dumps(summary, indent=1, default=str), "utf-8")
print(json.dumps(summary, indent=1, default=str), flush=True)
print("FINAL_RUN", best["run_id"], flush=True)
