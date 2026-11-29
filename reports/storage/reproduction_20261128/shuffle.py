"""Reproduce the v3 shuffled-label diagnostic using its original RNG progression across cutoffs."""

import argparse
import json
import os
import sys
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--clone", type=Path, required=True)
parser.add_argument("--input-repo", type=Path, required=True)
parser.add_argument("--out", type=Path, required=True)
parser.add_argument("--shards", type=int, default=1)
parser.add_argument("--shard", type=int, default=0)
parser.add_argument("--summarize", type=Path)
args = parser.parse_args()
clone = args.clone.resolve()
sys.path.insert(0, str(clone / "backend"))
os.environ["MAARU_ROOT"] = str(clone)
if not 0 <= args.shard < args.shards:
    parser.error("Choose a shard index from zero through --shards minus one")

import lightgbm  # noqa: F401
import numpy as np
import pandas as pd
from maaru.holdsell import DEV_END, calibrate, evaluate, model

reports = clone / "reports/storage"
rows = pd.read_parquet(
    args.input_repo / "data/processed/features_storage_v3.parquet",
    filters=[("target_end", "<=", pd.Timestamp(DEV_END))],
)
ledger = pd.read_csv(reports / "ledger_v3.csv").set_index("label")
predict = model.make_fp(json.loads(ledger.loc["V1", "features"]))
seed = 20261126
rng = np.random.default_rng(seed)
cuts = evaluate.cutoffs()
args.out.mkdir(parents=True, exist_ok=True)
if not args.summarize:
    for i, c in enumerate(cuts):
        train = rows[(rows.target_end < c) & rows.y.notna()]
        # Every shard advances over all cutoffs, including other shards, completed files
        # and the two tail cutoffs after the last scoreable issue. Only fitting is sharded.
        labels = rng.permutation(train.y.to_numpy())
        destination = args.out / (str(c.date()) + ".parquet")
        if i % args.shards != args.shard or destination.exists():
            continue
        nxt = cuts[i + 1] if i + 1 < len(cuts) else c + pd.DateOffset(months=1)
        test = rows[rows.issue.between(c, nxt, inclusive="left")]
        if test.empty:
            continue
        assert train.target_end.max() < test.issue.min()
        raw = predict(train.assign(y=labels), test)
        raw = raw[
            ["crop", "issue", "h", "target_end", "y", "vol13", *evaluate.QCOLS]
        ].assign(cutoff=c)
        temporary = destination.with_suffix(".part")
        raw.to_parquet(temporary, index=False)
        temporary.replace(destination)
        print(c.date(), len(raw), flush=True)
else:
    raw = pd.concat(
        [pd.read_parquet(f) for f in sorted(args.out.glob("*.parquet"))],
        ignore_index=True,
    )
    key = ["crop", "issue", "h"]
    expected = rows[rows.issue >= cuts[0]].set_index(key).sort_index()
    assert (
        raw.set_index(key).sort_index().index.equals(expected.index)
        and expected.index.is_unique
    )
    scored = evaluate.score(calibrate.apply(raw))
    # Refit weekly B0, as the original shuffle comparison uses an unweighted
    # mean over crop/horizon MAEs from the full weekly development baseline.
    b0 = evaluate.score(evaluate.walk_forward(rows, evaluate.fp_b0))
    archive = pd.read_csv(reports / "20261127T052614Z_baselines/scores.csv")
    reference = archive[archive.model == "B0"].set_index(["crop", "h"]).sort_index()
    fresh_b0 = b0.set_index(["crop", "h"]).sort_index()
    pd.testing.assert_index_equal(fresh_b0.index, reference.index)
    delta = float((fresh_b0.mae_p50 - reference.mae_p50).abs().max())
    shuffle_mae = float(scored.mae_p50.mean())
    reference_mae = float(b0.mae_p50.mean())
    criterion = 0.98 * reference_mae
    verdict = shuffle_mae >= criterion
    published = json.loads(
        (reports / ledger.loc["V6", "run_id"] / "summary_forecast.json").read_bytes()
    )
    result = {
        "seed": seed,
        "drawn_cutoffs": len(cuts),
        "nonempty_scored_folds": raw.cutoff.nunique(),
        "raw_rows": len(raw),
        "scored_rows": int(scored.n.sum()),
        "crop_horizon_slices": len(scored),
        "shuffle_mae_mean_across_slices": shuffle_mae,
        "refit_b0_mae_mean_across_slices": reference_mae,
        "b0_mae_max_abs_diff_from_archive": delta,
        "threshold_0_98_times_b0": criterion,
        "shuffle_ok": verdict,
        "matches_archived_pass": verdict == published["shuffle_ok"],
    }
    args.summarize.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result), flush=True)
