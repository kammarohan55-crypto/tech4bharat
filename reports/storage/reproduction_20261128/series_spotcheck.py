"""Run each series predictor on the first development fold using only pre-issue index weeks."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--clone", type=Path, required=True)
parser.add_argument("--input-repo", type=Path, required=True)
parser.add_argument("--scratch", type=Path, required=True)
parser.add_argument("--result", type=Path, required=True)
args = parser.parse_args()
clone = args.clone.resolve()
source = args.input_repo.resolve()
sys.path.insert(0, str(clone / "backend"))
os.environ["MAARU_ROOT"] = str(clone)
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"

import lightgbm  # noqa: F401
import numpy as np
import pandas as pd
import torch
from maaru.holdsell import DEV_END, evaluate, series_models

torch.set_num_threads(1)
torch.set_num_interop_threads(1)
ref = json.loads(
    subprocess.check_output(
        ["git", "-C", str(clone), "show", "HEAD:data/manifest.json"]
    )
)
hashes = {}
model_root = source / "data/raw/models"
for attr in ("CHRONOS_DIR", "TIMESFM_DIR"):
    original = getattr(series_models, attr)
    target = model_root / original.parent.name / original.name
    setattr(series_models, attr, target)
    for entry in ref["files"]:
        filepath = source / entry["path"]
        if filepath.parent == target:
            with filepath.open("rb") as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
            assert actual == entry["sha256"]
            hashes[entry["path"]] = actual
    assert (target / "model.safetensors").relative_to(source).as_posix() in hashes
processed = source / "data/processed"
first = evaluate.cutoffs()[0]
test = pd.read_parquet(
    processed / "features_storage_v3.parquet",
    filters=[("issue", "=", first), ("target_end", "<=", pd.Timestamp(DEV_END))],
)
index = pd.read_parquet(
    processed / "index_storage_weekly_v3.parquet", filters=[("week", "<", first)]
)
args.scratch.mkdir(parents=True, exist_ok=True)
series_models.INDEX = args.scratch / "pre-issue-index.parquet"
index.to_parquet(series_models.INDEX, index=False)
fields = ["crop", "issue", "h"]
report = {
    "cutoff": str(first.date()),
    "latest_input_week": str(index.week.max().date()),
    "model_sha256": hashes,
    "packages": {
        p: version(p) for p in ("torch", "chronos-forecasting", "statsforecast")
    },
    "folds": {},
}
base = source / "data/interim/f17_replay/20261127T075747Z_model_V6"
for name, fn in (
    ("ets", series_models.ets_fp),
    ("chronos2", series_models.chronos_fp),
    ("timesfm", series_models.timesfm_fp),
):
    actual = fn(None, test).dropna(subset=evaluate.QCOLS).set_index(fields).sort_index()
    ref = (
        pd.read_parquet(base / name / (str(first.date()) + ".parquet"))
        .set_index(fields)
        .sort_index()
    )
    assert actual.index.equals(ref.index)
    delta = np.abs(actual[evaluate.QCOLS].to_numpy() - ref[evaluate.QCOLS].to_numpy())
    report["folds"][name] = {
        "rows": len(actual),
        "quantiles": int(delta.size),
        "max_abs_difference": float(delta.max()),
    }
    print(name, report["folds"][name], flush=True)
    args.result.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
