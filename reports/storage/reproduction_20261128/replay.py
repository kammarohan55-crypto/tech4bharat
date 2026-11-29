"""Replay protocol v3 development outputs from a clean checkout and a separate input store.

Run with the project's Python. See README.md for the two commands and input boundaries.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

import lightgbm  # noqa: F401 -- load before pyarrow on Windows
import numpy as np
import pandas as pd
import yaml

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--clone", required=True, type=Path)
parser.add_argument("--input-repo", required=True, type=Path)
parser.add_argument("--scratch", required=True, type=Path)
parser.add_argument("--result", required=True, type=Path)
parser.add_argument("--fit-dir", type=Path, help="Fresh per-fold V1/V2 predictions")
args = parser.parse_args()
clone = args.clone.resolve()
source = args.input_repo.resolve()
scratch = args.scratch.resolve()
scratch.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(clone / "backend"))
os.environ["MAARU_ROOT"] = str(clone)

from maaru import config
from maaru.holdsell import DEV_END, calibrate, ensemble, evaluate, gates, run
from maaru.holdsell.decision_v3 import seasonal_rule_backtest
from maaru.holdsell.storage_rules import storage_rules


def git(*command):
    return subprocess.check_output(["git", "-C", str(clone), *command])


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def aligned(left, right, keys, columns):
    a = left.set_index(keys).sort_index()
    b = right.set_index(keys).sort_index()
    if not a.index.is_unique or not a.index.equals(b.index):
        raise ValueError(f"Development keys differ for {keys}")
    changes = {}
    for name in columns:
        if a[name].isna().ne(b[name].isna()).any():
            raise ValueError(f"Missingness differs for {name}")
        x, y = a[name].dropna(), b[name].dropna()
        if pd.api.types.is_numeric_dtype(x) and not pd.api.types.is_bool_dtype(x):
            changes[name] = float(
                np.abs(x.to_numpy(float) - y.to_numpy(float)).max(initial=0)
            )
        else:
            changes[name] = int((x.astype(str) != y.astype(str)).sum())
    return changes


def pooled(score):
    return float(np.average(score.pinball, weights=score.n))


def save():
    args.result.parent.mkdir(parents=True, exist_ok=True)
    args.result.write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )


store = clone / "reports/storage"
ledger = pd.read_csv(store / "ledger_v3.csv").set_index("label")
v6 = store / ledger.loc["V6", "run_id"]
ref_commit = git("rev-parse", "HEAD").decode().strip()
assert ref_commit == "1f0a152de3340c1dbfe06b026c4c64c782b751a3"
assert not git("status", "--porcelain", "--untracked-files=no")
snap = json.loads((v6 / "data_snapshot.json").read_bytes())
report = {
    "clean_commit": ref_commit,
    "packages": {
        p: version(p)
        for p in ("pandas", "numpy", "pyarrow", "lightgbm", "scikit-learn")
    },
    "dev_end": DEV_END,
    "input_sha256": {},
    "fits": {},
    "forecast": {},
}
for path in ledger.run_id:
    assert json.loads((store / path / "data_snapshot.json").read_bytes()) == snap
for name, expected in snap.items():
    rel = Path(name.replace("\\", "/"))
    path = (clone if rel.parts[0] == "reports" else source) / rel
    assert digest(path) == expected, name
    report["input_sha256"][rel.as_posix()] = expected
orig = "3bdf637a5dfd75ef54a03c85d4d88b0e821722d5"
cost_bytes = (
    git("show", orig + ":config/assumptions.yaml")
    .replace(b"\r\n", b"\n")
    .replace(b"\n", b"\r\n")
)
assumptions_sha = hashlib.sha256(cost_bytes).hexdigest()
assert all(
    yaml.safe_load((store / name / "config.yaml").read_bytes())["assumptions_sha256"]
    == assumptions_sha
    for name in ledger.run_id
)
config.ASSUMPTIONS_PATH = scratch / "assumptions.yaml"
config.ASSUMPTIONS_PATH.write_bytes(cost_bytes)
report["assumptions"] = {"git_commit": orig, "sha256": assumptions_sha}
features = source / "data/processed/features_storage_v3.parquet"
rows = pd.read_parquet(features, filters=[("target_end", "<=", pd.Timestamp(DEV_END))])
assert rows.target_end.max() <= pd.Timestamp(DEV_END)
metrics = ["n", "mae_p50", "pinball", "cov_10_90", "below_p10", "seasons"]
keys = ["crop", "issue", "h"]
raw_cols = [*keys, "cutoff", "target_end", "y", "vol13", *evaluate.QCOLS]
cache = source / "data/interim/f17_replay" / v6.name
parts = {}


def score_model(label, raw, scope):
    assert not raw.duplicated(keys).any() and raw.target_end.max() <= pd.Timestamp(
        DEV_END
    )
    cal = calibrate.apply(raw)
    fm_score = evaluate.score(run.first_mondays(cal))
    archive = store / ledger.loc[label, "run_id"]
    expected = pd.read_csv(archive / "scores_first_monday.csv")
    all_score = pd.concat(
        [
            evaluate.score(raw).assign(model=label + "_raw"),
            evaluate.score(cal).assign(model=label),
        ]
    )
    record = {
        "scope": scope,
        "first_monday_n": int(fm_score.n.sum()),
        "first_monday_pooled": pooled(fm_score),
        "first_monday_max_abs_difference": aligned(
            fm_score, expected, ["crop", "h"], metrics
        ),
    }
    if scope != "first-Monday fold cache":
        record["all_n"] = int(all_score.loc[all_score.model == label, "n"].sum())
        record["all_pooled"] = pooled(all_score[all_score.model == label])
        record["all_metric_max_abs_difference"] = aligned(
            all_score,
            pd.read_csv(archive / "scores.csv"),
            ["model", "crop", "h"],
            metrics,
        )
    record["rounded_ledger_metrics_match"] = bool(
        record["first_monday_n"] == ledger.loc[label, "rows_first_monday"]
        and round(record["first_monday_pooled"], 6)
        == ledger.loc[label, "pooled_pinball_first_monday"]
        and record["all_n"] == ledger.loc[label, "rows"]
        and round(record["all_pooled"], 6) == ledger.loc[label, "pooled_pinball"]
    )
    report["forecast"][label] = record
    return cal


for label, comp in (
    ("V1", "lgbm"),
    ("V3", "ets"),
    ("V4", "chronos2"),
    ("V5", "timesfm"),
):
    files = sorted((cache / comp).glob("*.parquet"))
    index = hashlib.sha256()
    for path in files:
        index.update((path.name + " " + digest(path) + "\n").encode())
    combined = pd.concat(
        [pd.read_parquet(path, columns=raw_cols) for path in files], ignore_index=True
    )
    combined = combined.sort_values(keys).reset_index(drop=True)
    reference = (
        pd.read_parquet(cache / (comp + ".parquet"), columns=raw_cols)
        .sort_values(keys)
        .reset_index(drop=True)
    )
    pd.testing.assert_frame_equal(combined, reference, check_exact=True)
    parts[comp] = combined
    report["fits"][comp] = {
        "fold_files": len(files),
        "fold_digest_list_sha256": index.hexdigest(),
        "aggregate_sha256": digest(cache / (comp + ".parquet")),
        "rows": len(combined),
    }
    if label != "V1":
        score_model(label, combined, "all first-Monday series folds from cache")

ensemble_raw, weights = ensemble.combine(parts)
cal = score_model(
    "V6", ensemble_raw, "new ensemble and calibration from cached component forecasts"
)
expected = pd.read_csv(v6 / "ensemble_weights.csv", parse_dates=["cutoff"])
report["weights"] = {
    "rows": len(weights),
    "max_abs_difference": aligned(
        weights, expected, ["cutoff", "h", "component"], ["weight", "matured"]
    ),
}
dev_pred = cal[[*keys, "target_end", "y", *evaluate.QCOLS]].merge(
    rows[[*keys, "base_log", "vol13"]], on=keys, validate="one_to_one"
)
bases = {}
report["baselines"] = {}
for name, fn in (
    ("B0", evaluate.fp_b0),
    ("B1", evaluate.fp_b1),
    ("B2", evaluate.fp_b2),
):
    # Train on every matured weekly outcome, score the common first-Monday issues.
    baseline = evaluate.walk_forward(
        rows, lambda tr, te, fn=fn: fn(tr, run.first_mondays(te))
    )
    bases[name] = baseline
    score = evaluate.score(baseline)
    ref = pd.read_csv(store / "20261127T052614Z_baselines/scores_first_monday.csv")
    report["baselines"][name] = {
        "pooled": pooled(score),
        "n": int(score.n.sum()),
        "differences": aligned(score, ref[ref.model == name], ["crop", "h"], metrics),
    }
fg = gates.forecast_gates(dev_pred, bases)
calc_fg = pd.DataFrame([{"crop": c, "h": h, **vals} for (c, h), vals in fg.items()])
ref_fg = pd.read_csv(v6 / "forecast_gates.csv")
report["forecast_gates"] = {
    "slices": len(calc_fg),
    "F1": int(calc_fg.F1.sum()),
    "F2": int(calc_fg.F2.sum()),
    "differences": aligned(
        calc_fg, ref_fg, ["crop", "h"], ref_fg.columns.difference(["crop", "h"])
    ),
}
costs = gates.central_costs_by_crop(sorted(dev_pred.crop.unique()))
rules = storage_rules()
rules_a = gates.decision_backtest(
    dev_pred, bases["B1"], gates.central_costs(), costs_by_crop=costs, storage=rules
)
rules_b = seasonal_rule_backtest(bases["B1"], rows, costs, rules)
results = {}
report["decision"] = {}
for name, episodes in (("a", rules_a), ("b", rules_b)):
    ref = pd.read_csv(v6 / f"decision_backtest_rule_{name}.csv", parse_dates=["issue"])
    deltas = aligned(
        episodes, ref, ["crop", "issue"], ref.columns.difference(["crop", "issue"])
    )
    results[name] = gates.decision_gates(episodes)
    report["decision"][name] = {
        "episodes": len(episodes),
        "holds": int(episodes.model_h.notna().sum()),
        "max_abs_difference": deltas,
        "D1_pass": [k for k, v in results[name].items() if v["D1"]],
    }
choice = {
    c: "a"
    if results["a"].get(c, {}).get("D1")
    else ("b" if results["b"].get(c, {}).get("D1") else None)
    for c in sorted(calc_fg.crop.unique())
}
published = json.loads((v6 / "rules.json").read_bytes())
record = pd.DataFrame(
    [
        {
            "crop": c,
            "rule": rule,
            **{
                f"{name}_{k}": v
                for name in ("a", "b")
                for k, v in results[name].get(c, {}).items()
            },
        }
        for c, rule in choice.items()
    ]
)
expected = pd.read_csv(v6 / "decision_gates_v3.csv")
report["decision"]["gate_differences"] = aligned(
    record, expected, ["crop"], expected.columns.difference(["crop"])
)
report["decision"]["chosen_rules_match"] = choice == published
actual_status = {
    c: {
        str(h): "enabled"
        if (
            choice[c] == "b" or (choice[c] == "a" and fg[c, h]["F1"] and fg[c, h]["F2"])
        )
        else "research"
        for cc, h in fg
        if cc == c
    }
    for c in choice
}
report["decision"]["slice_status_matches"] = actual_status == json.loads(
    (v6 / "gates.json").read_bytes()
)
save()


def issue_time_sensitivity(raw, original):
    """Change only the original test-fold volatility fallback for affected earlier issues."""
    revised = original.copy()
    for (cutoff, h), group in raw.groupby(["cutoff", "h"]):
        missing = group[group.vol13.isna() | (group.vol13 <= 0)]
        missing = missing.loc[missing.issue < group.issue.max()]
        if missing.empty:
            continue
        available = raw[
            (raw.h == h)
            & (raw.target_end < cutoff)
            & raw.y.notna()
            & (raw.cutoff >= cutoff - pd.DateOffset(years=calibrate.CAL_YEARS))
        ]
        if len(available) < calibrate.MIN_CAL:
            continue
        corrections = calibrate.offsets(available)
        for issue, subset in missing.groupby("issue"):
            prefix = group[group.issue <= issue]
            scale = pd.Series(calibrate._scale(prefix), index=prefix.index).loc[
                subset.index
            ]
            q = subset[evaluate.QCOLS].copy()
            for (lo, hi), correction in corrections.items():
                q[lo] -= correction * scale
                q[hi] += correction * scale
            revised.loc[subset.index, evaluate.QCOLS] = np.sort(q.to_numpy(), axis=1)
    delta = (revised[evaluate.QCOLS] - original[evaluate.QCOLS]).abs().max(axis=1)
    changed = (delta > 1e-12) & raw.y.notna()
    return {
        "all_pooled": pooled(evaluate.score(revised)),
        "first_monday_pooled": pooled(evaluate.score(run.first_mondays(revised))),
        "changed_scored_rows": int(changed.sum()),
        "changed_first_monday_scored_rows": int(
            (changed & (raw.issue.dt.day <= 7)).sum()
        ),
        "max_abs_change_to_a_scored_quantile": float(delta[raw.y.notna()].max()),
    }


if args.fit_dir:
    for label in ("V1", "V2"):
        files = sorted(args.fit_dir.glob("*/" + label + ".parquet"))
        forecasts = pd.concat([pd.read_parquet(p) for p in files], ignore_index=True)
        eligible = rows[rows.issue >= evaluate.cutoffs()[0]]
        expected = set(map(tuple, eligible[keys].to_numpy()))
        assert set(map(tuple, forecasts[keys].to_numpy())) == expected
        cal = score_model(label, forecasts, "fresh fits on all weekly issues")
        report["forecast"][label]["issue_time_sensitivity"] = issue_time_sensitivity(
            forecasts, cal
        )
        report["fits"][label] = {
            "nonempty_folds": len(files),
            "raw_rows": len(forecasts),
        }
        if label == "V1":
            fresh = run.first_mondays(forecasts)
            report["fits"][label]["per_quantile_max_diff_from_earlier_cache"] = aligned(
                fresh, parts["lgbm"], keys, evaluate.QCOLS
            )
    save()
