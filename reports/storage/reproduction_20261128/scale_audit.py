"""Find original V1/V2 test rows whose volatility fallback reads a later issue."""

import argparse
import json
import os
import sys
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--clone", type=Path, required=True)
parser.add_argument("--input-repo", type=Path, required=True)
parser.add_argument("--result", type=Path, required=True)
args = parser.parse_args()
clone = args.clone.resolve()
sys.path.insert(0, str(clone / "backend"))
os.environ["MAARU_ROOT"] = str(clone)
import lightgbm  # noqa: F401
import numpy as np
import pandas as pd
from maaru.holdsell import DEV_END, calibrate, evaluate

cols = ["crop", "issue", "h", "target_end", "y", "vol13"]
frame = pd.read_parquet(
    args.input_repo / "data/processed/features_storage_v3.parquet",
    columns=cols,
    filters=[("target_end", "<=", pd.Timestamp(DEV_END))],
)
cutoffs = evaluate.cutoffs()
frame = frame[frame.issue >= cutoffs[0]].copy()
frame["cutoff"] = pd.DatetimeIndex(cutoffs)[
    np.searchsorted(cutoffs, frame.issue, side="right") - 1
]
affected = []
for (cutoff, h), group in frame.groupby(["cutoff", "h"]):
    history = frame[
        (frame.h == h)
        & (frame.target_end < cutoff)
        & (frame.cutoff >= cutoff - pd.DateOffset(years=calibrate.CAL_YEARS))
        & frame.y.notna()
    ]
    if len(history) < calibrate.MIN_CAL:
        continue
    full = calibrate._scale(group)
    for t in group.issue.unique():
        if t == group.issue.max():
            continue
        earlier = group[group.issue <= t]
        available = pd.Series(calibrate._scale(earlier), index=earlier.index)
        scored = group.issue.eq(t) & group.y.notna()
        for row, orig in zip(group.loc[scored].itertuples(), full[scored], strict=True):
            if abs(orig - available[row.Index]) > 1e-12:
                affected.append(
                    {
                        "crop": row.crop,
                        "issue": str(row.issue.date()),
                        "h": int(h),
                        "full_fold": orig,
                        "through_issue": float(available[row.Index]),
                        "first_monday": bool(row.issue.day <= 7),
                    }
                )
result = {
    "same_protocol_fallback_applied_with_data_cut_at_issue": True,
    "affected_scored_rows_per_lightgbm_candidate": len(affected),
    "affected_first_monday_rows_per_candidate": sum(
        r["first_monday"] for r in affected
    ),
    "first_example": affected[0] if affected else None,
    "max_abs_relative_scale_change": max(
        abs(r["full_fold"] / r["through_issue"] - 1) for r in affected
    )
    if affected
    else 0,
}
args.result.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
