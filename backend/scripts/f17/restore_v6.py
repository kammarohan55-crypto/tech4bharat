"""Replay the four frozen development predictors without appending a ledger entry or opening the lockbox.

Run from the project root with the F17 environment. An optional component name computes just that
component. 'combine' verifies the replay against the committed results before installing the two Parquets.
"""

import argparse
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

import lightgbm  # noqa: F401  (D73: import before pyarrow)
import numpy as np
import pandas as pd

from maaru.config import REPO_ROOT
from maaru.data.manifest import Manifest, sha256_file
from maaru.holdsell import (
    DEV_END,
    PROCESSED,
    REPORTS,
    TEST_START,
    WEEKLY_DATA,
    calibrate,
    ensemble,
    evaluate,
    run,
    series_models,
)
from maaru.holdsell.model import make_fp

RUN = "20261127T075747Z_model_V6"
OUT = REPORTS / RUN
CACHE = REPO_ROOT / "data/interim/f17_replay" / RUN
NAMES = ("lgbm", "ets", "chronos2", "timesfm")
RAW_COLS = ["crop", "issue", "h", "cutoff", "target_end", "y", "vol13", *evaluate.QCOLS]
CAL_COLS = ["crop", "issue", "h", "target_end", "y", *evaluate.QCOLS]


def write_parquet(frame, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
    try:
        frame.to_parquet(temp, index=False)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def verify_inputs():
    if WEEKLY_DATA.resolve() != PROCESSED.resolve():
        raise ValueError("Unset MAARU_F17_DATA_DIR to replay the frozen development snapshot")
    snapshot = json.loads((OUT / "data_snapshot.json").read_text("utf-8"))
    entries = {entry["path"]: entry["sha256"] for entry in Manifest().files()}
    for folder in (series_models.CHRONOS_DIR, series_models.TIMESFM_DIR):
        for filename in ("config.json", "model.safetensors"):
            relative = (folder / filename).relative_to(REPO_ROOT).as_posix()
            snapshot[relative] = entries[relative]
    for name, expected in snapshot.items():
        path = REPO_ROOT / name.replace("\\", "/")
        if not path.is_file() or sha256_file(path) != expected:
            raise ValueError(f"Restore the original development snapshot before replay: {name}")


def component(name, start=TEST_START, recompute=False):
    feats = json.loads((OUT / "summary_forecast.json").read_text("utf-8"))["lgbm_features"]
    predict = {
        "lgbm": make_fp(feats),
        "ets": series_models.ets_fp,
        "chronos2": series_models.chronos_fp,
        "timesfm": series_models.timesfm_fp,
    }[name]
    rows = run.feature_rows()

    def predict_fold(train, test):
        cutoff = test["issue"].min()
        path = CACHE / name / f"{cutoff.date()}.parquet"
        if path.exists() and not recompute:
            return pd.read_parquet(path)
        pred = predict(train, run.first_mondays(test) if name == "lgbm" else test)
        pred = pred.loc[pred["target_end"] <= pd.Timestamp(DEV_END)].dropna(subset=evaluate.QCOLS)
        pred = pred.assign(cutoff=cutoff)[RAW_COLS]
        write_parquet(pred, path)
        print(name, cutoff.date(), len(pred), flush=True)
        return pred

    raw = evaluate.walk_forward(rows, predict_fold, start=start)
    if start == TEST_START:
        write_parquet(raw[RAW_COLS], CACHE / f"{name}.parquet")
    print(f"{name}: {len(raw)} rows from {start}", flush=True)


def combine():
    parts = {name: pd.read_parquet(CACHE / f"{name}.parquet") for name in NAMES}
    raw, weights = ensemble.combine(parts)
    pred = calibrate.apply(raw)
    expected = pd.read_csv(OUT / "scores.csv").set_index(["model", "crop", "h"]).sort_index()
    actual = pd.concat([evaluate.score(raw).assign(model="V6_raw"), evaluate.score(pred).assign(model="V6")])
    actual = actual.set_index(["model", "crop", "h"]).sort_index()
    pd.testing.assert_index_equal(actual.index, expected.index)
    for col in ("n", "seasons", "cov_10_90", "below_p10", "mae_p50", "pinball"):
        print(f"{col}: maximum difference {abs(expected[col] - actual[col]).max():.9g}", flush=True)
        np.testing.assert_allclose(actual[col], expected[col], rtol=0, atol=1e-5)
    key = ["cutoff", "h", "component"]
    reference = pd.read_csv(OUT / "ensemble_weights.csv", parse_dates=["cutoff"]).set_index(key).sort_index()
    replay = weights.set_index(key).sort_index()
    pd.testing.assert_index_equal(replay.index, reference.index)
    np.testing.assert_array_equal(replay["matured"], reference["matured"])
    np.testing.assert_allclose(replay["weight"], reference["weight"], rtol=0, atol=1e-5)
    if raw.duplicated(ensemble.KEY).any() or raw["target_end"].max() > pd.Timestamp(DEV_END):
        raise ValueError("Invalid development prediction keys or dates")
    from maaru.holdsell.issue import accuracy

    archived = json.loads((REPORTS / "20261127T110230Z_release/release.json").read_text("utf-8"))
    rows = run.feature_rows()
    checks, max_rupees = 0, 0.0
    for crop, info in archived["crops"].items():
        history = accuracy(RUN, rows, crop, predictions=pred)
        expected_history = info["accuracy"]
        if history["by_h"] != expected_history["by_h"] or history["past_h"] != expected_history["past_h"]:
            raise ValueError(f"Accuracy summary disagrees with published release for {crop}")
        for actual_row, reference_row in zip(history["past"], expected_history["past"], strict=True):
            if actual_row["date"] != reference_row["date"] or actual_row["actual"] != reference_row["actual"]:
                raise ValueError(f"Sale window or realised price differs for {crop}")
            for field in ("low", "forecast", "high"):
                max_rupees = max(max_rupees, abs(actual_row[field] - reference_row[field]))
            checks += 1
    print(f"{checks} archived forecasts checked; maximum rounded price difference {max_rupees}", flush=True)
    if max_rupees > 1:
        raise ValueError("Restored forecasts differ from the published range beyond whole-rupee rounding")
    for name, frame in (("predictions_raw", raw[RAW_COLS]), ("predictions", pred[CAL_COLS])):
        path = OUT / f"{name}.parquet"
        write_parquet(frame, path)
        pd.testing.assert_frame_equal(pd.read_parquet(path), frame.reset_index(drop=True))
        print(f"{len(frame)} rows: {path.name} sha256={sha256_file(path)}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", nargs="?", choices=[*NAMES, "combine", "all"], default="all")
    parser.add_argument(
        "--from-month", default=TEST_START, help="precompute monthly checkpoints from YYYY-MM-01"
    )
    parser.add_argument(
        "--recompute", action="store_true", help="rebuild cached folds for the selected component"
    )
    args = parser.parse_args()
    step = args.step
    if args.from_month != TEST_START and step not in NAMES:
        parser.error("--from-month requires a component name")
    verify_inputs()
    for name in NAMES:
        if step in (name, "all"):
            component(name, args.from_month, args.recompute)
    if step in ("combine", "all"):
        combine()
