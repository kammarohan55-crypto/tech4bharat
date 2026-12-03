"""2026 out-of-sample check of the Store-tab price outlook (F17 final spec V6), from the already-opened lockbox.

Every forecast below was made by the frozen model, retrained each month on data before its issue date only
(cutoff == issue, protocol v3), for sale windows starting Dec 2025 or later. Here we only re-express the saved
log-change forecasts in rupees and compare with what happened and with "price stays the same".
Output: reports/assessment/20261202_forecast_2026/ (CSV + JSON + README).
"""

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[3]  # repo root (backend/scripts/qa/<file>)

import json
import subprocess

import numpy as np
import pandas as pd

LOCK = ROOT / "reports/storage/20261127T111722Z_lockbox"
OUT = ROOT / "reports/assessment/20261202_forecast_2026"
OUT.mkdir(parents=True, exist_ok=True)
MAIN = ["paddy", "ragi", "maize", "tur", "groundnut", "onion", "potato"]

p = pd.read_parquet(LOCK / "predictions_V6.parquet")
assert (p["cutoff"] == p["issue"]).all() and (p["target_end"] >= "2025-12-01").all()
f = pd.read_parquet(
    ROOT / "data/processed/features_storage_v3.parquet",
    columns=["crop", "issue", "h", "base_log", "window_start"],
)
d = p.merge(f, on=["crop", "issue", "h"], how="left").dropna(subset=["y", "q0.5", "base_log"])
d = d[(d["issue"] >= "2026-01-01")]
e = np.exp
d = d.assign(
    base=e(d["base_log"]),
    predicted=e(d["base_log"] + d["q0.5"]),
    low=e(d["base_log"] + d["q0.1"]),
    high=e(d["base_log"] + d["q0.9"]),
    actual=e(d["base_log"] + d["y"]),
)
d["model_err_pct"] = 100 * (d["predicted"] - d["actual"]).abs() / d["actual"]
d["no_change_err_pct"] = 100 * (d["base"] - d["actual"]).abs() / d["actual"]
d["in_range"] = (d["y"] >= d["q0.1"]) & (d["y"] <= d["q0.9"])
d["actual_change_pct"] = 100 * (d["actual"] / d["base"] - 1)
d["predicted_change_pct"] = 100 * (d["predicted"] / d["base"] - 1)
big = d["actual_change_pct"].abs() >= 5
d["direction_right"] = np.where(
    big, np.sign(d["predicted_change_pct"]) == np.sign(d["actual_change_pct"]), np.nan
)
d["sale_month"] = (d["window_start"] + pd.Timedelta(days=14)).dt.strftime("%Y-%m")
d["issue_month"] = d["issue"].dt.strftime("%Y-%m")
cols = [
    "crop",
    "issue_month",
    "h",
    "sale_month",
    "base",
    "predicted",
    "low",
    "high",
    "actual",
    "predicted_change_pct",
    "actual_change_pct",
    "model_err_pct",
    "no_change_err_pct",
    "in_range",
    "direction_right",
]
out = d[cols].sort_values(["crop", "h", "issue_month"]).round(1)
out.to_csv(OUT / "predicted_vs_actual_2026.csv", index=False)


def summ(g):
    dr = g["direction_right"].dropna()
    return pd.Series(
        {
            "n": len(g),
            "model_err_pct": g["model_err_pct"].mean(),
            "no_change_err_pct": g["no_change_err_pct"].mean(),
            "model_beats_no_change_share": (g["model_err_pct"] < g["no_change_err_pct"]).mean(),
            "range_held_share": g["in_range"].mean(),
            "big_moves": len(dr),
            "direction_right_share": dr.mean() if len(dr) else np.nan,
        }
    )


by_h = d.groupby("h").apply(summ, include_groups=False).round(3)
by_crop_h3 = d[d["h"] == 3].groupby("crop").apply(summ, include_groups=False).round(3)
by_crop_h1 = d[d["h"] == 1].groupby("crop").apply(summ, include_groups=False).round(3)
by_h.to_csv(OUT / "summary_by_horizon.csv")
by_crop_h3.to_csv(OUT / "summary_by_crop_h3.csv")
by_crop_h1.to_csv(OUT / "summary_by_crop_h1.csv")

# whole lockbox (all windows Dec 2025 -> Nov 2026, all issues), model vs the pre-registered baselines
s = pd.read_csv(LOCK / "scores.csv")
lock = (
    s[s["model"].isin(["V6", "B0", "B1"])]
    .groupby(["model", "h"])
    .apply(
        lambda g: pd.Series(
            {
                "mae_log": np.average(g["mae_p50"], weights=g["n"]),
                "coverage": np.average(g["cov_10_90"], weights=g["n"]),
                "pinball": np.average(g["pinball"], weights=g["n"]),
            }
        ),
        include_groups=False,
    )
    .round(4)
)
lock.to_csv(OUT / "lockbox_model_vs_baselines.csv")

commit = subprocess.run(
    ["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True
).stdout.strip()
meta = {
    "source_predictions": str((LOCK / "predictions_V6.parquet").relative_to(ROOT)),
    "features": "data/processed/features_storage_v3.parquet",
    "issues": [str(d["issue"].min().date()), str(d["issue"].max().date())],
    "rows": int(len(d)),
    "git_commit": commit,
    "no_look_ahead_check": "cutoff == issue for every row; windows start Dec 2025+",
}
(OUT / "meta.json").write_text(json.dumps(meta, indent=2), "utf-8")

pd.set_option("display.width", 200)
print(meta)
print("\nBY HORIZON (2026 issues, all 22 crops)\n", by_h)
print("\nH=3 BY CROP\n", by_crop_h3)
print("\nH=1 BY CROP\n", by_crop_h1.loc[[c for c in MAIN if c in by_crop_h1.index]])
print("\nLOCKBOX (all windows) V6 vs B0 no-change vs B1 seasonal\n", lock)
show = out[(out["crop"].isin(MAIN)) & (out["h"] == 3)]
print(
    "\nMAIN CROPS, 3 MONTHS AHEAD\n",
    show[
        [
            "crop",
            "issue_month",
            "sale_month",
            "base",
            "predicted",
            "low",
            "high",
            "actual",
            "model_err_pct",
            "no_change_err_pct",
            "in_range",
        ]
    ].to_string(index=False),
)
