"""Fit one shard of both frozen LightGBM specifications on the full development period."""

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
args = parser.parse_args()
clone = args.clone.resolve()
sys.path.insert(0, str(clone / "backend"))
os.environ["MAARU_ROOT"] = str(clone)
if not 0 <= args.shard < args.shards:
    parser.error("--shard must be between zero and --shards minus one")

import lightgbm
import numpy as np
import pandas as pd
from maaru.holdsell import DEV_END, evaluate, model
from maaru.holdsell.targets import QUANTILES

features_file = args.input_repo / "data/processed/features_storage_v3.parquet"
features = pd.read_parquet(
    features_file, filters=[("target_end", "<=", pd.Timestamp(DEV_END))]
)
ledger = pd.read_csv(clone / "reports/storage/ledger_v3.csv").set_index("label")
cutoffs = evaluate.cutoffs()
for i in range(args.shard, len(cutoffs), args.shards):
    cutoff = cutoffs[i]
    folder = args.out / str(cutoff.date())
    folder.mkdir(parents=True, exist_ok=True)
    needed = [
        name for name in ("V1", "V2") if not (folder / (name + ".parquet")).exists()
    ]
    next_cutoff = (
        cutoffs[i + 1] if i + 1 < len(cutoffs) else cutoff + pd.DateOffset(months=1)
    )
    train = features[(features.target_end < cutoff) & features.y.notna()]
    test = features[features.issue.between(cutoff, next_cutoff, inclusive="left")]
    if not needed or test.empty:
        continue
    assert train.target_end.max() < test.issue.min()
    train, test_x = model.with_b1(train, test)
    for label in needed:
        predictors = json.loads(ledger.loc[label, "features"])
        quantiles = []
        for q in QUANTILES:
            estimator = lightgbm.LGBMRegressor(alpha=q, **model.PARAMS)
            estimator.fit(train[predictors], train.y, categorical_feature=["crop_code"])
            quantiles.append(estimator.predict(test_x[predictors]))
        fold = test[["crop", "issue", "h", "target_end", "y", "vol13"]].copy()
        fold["cutoff"] = cutoff
        fold[evaluate.QCOLS] = np.sort(np.column_stack(quantiles), axis=1)
        temporary = folder / (label + ".part")
        fold.to_parquet(temporary, index=False)
        temporary.replace(folder / (label + ".parquet"))
        print(label, cutoff.date(), len(fold), flush=True)
