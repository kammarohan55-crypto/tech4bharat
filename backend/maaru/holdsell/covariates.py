"""Prospective paired CPU model experiment, kept outside the frozen state forecast."""

import hashlib
import json
import os
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from maaru.data.crops import storage_crops
from maaru.data.manifest import sha256_file
from maaru.holdsell import PROCESSED, REPORTS
from maaru.holdsell.market import WEEK, _inputs, latest_id, verified
from maaru.holdsell.series_models import CHRONOS_DIR, HORIZON_WEEKS, TIMESFM_DIR, _chronos, load_timesfm
from maaru.holdsell.targets import QUANTILES

IMPLEMENTATION_SHA256 = sha256_file(Path(__file__))


def inputs(state, arrivals, msp, issue):
    future = pd.date_range(issue, periods=HORIZON_WEEKS, freq="W-MON")
    dates = pd.date_range(state.index.min(), future[-1], freq="W-MON")
    phase = 2 * np.pi * (dates.dayofyear - 1) / 365.2425
    cov = pd.DataFrame({"sin": np.sin(phase), "cos": np.cos(phase)}, index=dates)
    observed = arrivals[arrivals.index < issue].reindex(dates)
    cov["arrivals"] = np.log1p(observed.where(observed >= 0)).shift(HORIZON_WEEKS)
    if not msp.empty:
        known = msp[msp.available_at <= issue].sort_values(["available_at", "crop_year"])
        if len(known):
            values = (
                known.drop_duplicates("available_at", keep="last").set_index("available_at").msp_inr_per_q
            )
            cov["msp"] = np.log(values.reindex(dates, method="ffill"))
    history = cov.loc[cov.index < issue].assign(target=state).tail(1024)
    missing = history.isna().any(axis=1)
    if missing.any():
        history = history.loc[missing[missing].index[-1] + WEEK :]
    if len(history) < 60 or cov.loc[future].isna().any().any():
        return None
    target = history.pop("target").to_numpy(dtype=np.float32)
    past = {c: history[c].to_numpy(dtype=np.float32) for c in history}
    ahead = {c: cov.loc[future, c].to_numpy(dtype=np.float32) for c in history}
    return target, past, ahead


@lru_cache(maxsize=1)
def _research_timesfm():
    # Instantiate a separate model. Changing the backcast setting on the shared
    # price-only model would change the shape returned to the frozen forecaster.
    return load_timesfm(backcast=True)


def paths(target, past, ahead):
    import torch

    torch.set_num_threads(min(torch.get_num_threads(), 4))
    result = {}
    chronos = _chronos()
    for label, batch in [
        ("plain", [target]),
        ("covariates", [{"target": target, "past_covariates": past, "future_covariates": ahead}]),
    ]:
        q, _ = chronos.predict_quantiles(
            batch, prediction_length=HORIZON_WEEKS, quantile_levels=list(QUANTILES)
        )
        result["chronos_" + label] = q[0].reshape(HORIZON_WEEKS, len(QUANTILES)).numpy()
    tf = _research_timesfm()
    _, q0 = tf.forecast(inputs=[target], horizon=HORIZON_WEEKS)
    _, q1 = tf.forecast_with_covariates(
        inputs=[target],
        dynamic_numerical_covariates={c: [np.r_[past[c], ahead[c]]] for c in past},
        force_on_cpu=True,
    )
    for label, raw in [("plain", q0), ("covariates", q1)]:
        q = np.asarray(raw[0])[-HORIZON_WEEKS:]
        result["timesfm_" + label] = np.column_stack(
            [q[:, 1], (q[:, 2] + q[:, 3]) / 2, q[:, 5], (q[:, 7] + q[:, 8]) / 2, q[:, 9]]
        )
    for array in result.values():
        if array.shape != (HORIZON_WEEKS, 5) or not np.isfinite(array).all():
            raise ValueError("Model returned an incomplete weekly path")
    return result


def experiment(crop, run_id=None):
    run_id = run_id or latest_id()
    folder = REPORTS / "covariates" / run_id
    if crop not in {c["key"] for c in storage_crops()}:
        raise ValueError("Unknown crop")
    dest = folder / f"{crop}.json"
    if dest.exists():
        return dest
    release, snap, _, state, issue = _inputs(run_id, crop)
    for model in (CHRONOS_DIR, TIMESFM_DIR):
        for f in ("model.safetensors", "config.json"):
            verified(model / f, snap)
    msp = pd.read_parquet(verified(PROCESSED / "msp.parquet", snap))
    names = next(c for c in storage_crops() if c["key"] == crop).get("cacp_msp_names") or []
    msp = msp[(msp.crop == crop) & msp.cacp_name.isin(names[:1])].dropna(subset=["msp_inr_per_q"])
    from maaru.config import REPO_ROOT

    daily = pd.read_parquet(
        verified(REPO_ROOT / release["weekly_refresh"]["daily_file"], snap),
        columns=["date", "available_at", "arrivals"],
        filters=[("crop", "=", crop), ("unit", "=", "Quintal")],
    )
    daily = daily[(daily.date < issue) & (daily.available_at <= issue) & (daily.arrivals >= 0)]
    week = daily.date - pd.to_timedelta(daily.date.dt.weekday, unit="D")
    weekly_arrivals = daily.groupby(week).arrivals.sum(min_count=1)
    prepared = inputs(state, weekly_arrivals, msp, issue)
    record = {
        "crop": crop,
        "release": run_id,
        "week": str(issue.date()),
        "windows": [],
        "release_sha256": sha256_file(REPORTS / run_id / "release.json"),
        "snapshot_sha256": sha256_file(REPORTS / run_id / "data_snapshot.json"),
        "code_sha256": IMPLEMENTATION_SHA256,
    }
    if prepared is None:
        record["reason"] = "insufficient contiguous observations"
    else:
        target, past, ahead = prepared
        record.update(
            context_weeks=len(target),
            covariates=list(past),
            input_sha256=hashlib.sha256(
                b"".join(a.tobytes() for a in [target, *past.values(), *ahead.values()])
            ).hexdigest(),
        )
        predicted = paths(target, past, ahead)
        for w in release["crops"][crop]["windows"]:
            start = int((pd.Timestamp(w["window_start"]) - issue) / WEEK)
            if start < 0 or start + 4 > HORIZON_WEEKS:
                raise ValueError("Sale window outside forecast path")
            record["windows"].append(
                {
                    "h": w["h"],
                    "start": w["window_start"],
                    "end": w["window_end"],
                    **{
                        k: np.exp(np.sort(np.median(v[start : start + 4], axis=0)))
                        .round()
                        .astype(int)
                        .tolist()
                        for k, v in predicted.items()
                    },
                }
            )
    when = datetime.now(UTC)
    record["recorded_at"] = when.isoformat()
    record["prospective"] = bool(
        issue >= pd.Timestamp("2026-12-01")
        and record["windows"]
        and when.astimezone(ZoneInfo("Asia/Kolkata")).date().isoformat()
        < min(w["start"] for w in record["windows"])
    )
    folder.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", dir=folder, delete=False, encoding="utf-8") as tmp:
        json.dump(record, tmp, indent=2, allow_nan=False)
    try:
        # Link the complete file only if the issue/crop did not already publish during this run.
        try:
            os.link(tmp.name, dest)
        except FileExistsError:
            pass
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    return dest


def paired_report(archives, outcomes):
    from collections import defaultdict

    from maaru.holdsell.live import metrics

    matched = {}
    for outcome in outcomes:
        key = (outcome["release"], outcome["week"], outcome["crop"], outcome["h"])
        if key in matched:
            raise ValueError("Duplicate first-observed outcome")
        matched[key] = outcome
    groups = defaultdict(list)
    seen = set()
    pending = pilots = eligible = 0
    for run in archives:
        for w in run["windows"]:
            if not run["prospective"]:
                pilots += 1
                continue
            issued = datetime.fromisoformat(run["recorded_at"]).astimezone(ZoneInfo("Asia/Kolkata")).date()
            if issued.isoformat() >= w["start"] or run["week"] < "2026-12-01":
                raise ValueError("Forecast missed its prospective cutoff")
            eligible += 1
            issue_key = (run["week"], run["crop"], w["h"])
            if issue_key in seen:
                raise ValueError("Duplicate prospective crop, horizon and issue week")
            seen.add(issue_key)
            key = (run["release"], run["week"], run["crop"], w["h"])
            row = matched.get(key)
            if row is None:
                pending += 1
                continue
            for model in ("chronos", "timesfm"):
                plain, cov = [
                    metrics(row["actual_log"], w[f"{model}_{arm}"]) for arm in ("plain", "covariates")
                ]
                groups[(run["crop"], w["h"], model)].append((plain, cov))
    slices = []
    for (crop, h, model), pairs in sorted(groups.items()):
        slice_result = {
            "crop": crop,
            "h": h,
            "model": model,
            "paired_issues": len(pairs),
            "reached_52_issues": len(pairs) >= 52,
        }
        slices.append(slice_result)
        if len(pairs) < 52:
            continue
        averages = {
            arm: {k: float(np.mean([p[i][k] for p in pairs])) for k in pairs[0][i]}
            for i, arm in enumerate(("plain", "covariates"))
        }
        slice_result.update(
            averages, pinball_change=averages["covariates"]["pinball"] - averages["plain"]["pinball"]
        )
    return {"pilot_windows": pilots, "prospective_windows": eligible, "pending": pending, "slices": slices}


def score_experiments():
    from maaru.holdsell.live import write

    folder = REPORTS / "covariates"
    records, outcomes, sources = [], [], {}
    for path in sorted(folder.glob("*/*.json")):
        record = json.loads(path.read_text("utf-8"))
        if (path.parent.name, path.stem) != (record["release"], record["crop"]):
            raise ValueError("Experiment archive identity mismatch")
        if record["release_sha256"] != sha256_file(REPORTS / record["release"] / "release.json"):
            raise ValueError("Experiment release fingerprint changed")
        if record["snapshot_sha256"] != sha256_file(REPORTS / record["release"] / "data_snapshot.json"):
            raise ValueError("Experiment input snapshot fingerprint changed")
        sources[path.relative_to(REPORTS).as_posix()] = sha256_file(path)
        records.append(record)
    for path in sorted((REPORTS / "live").glob("*.scores.json")):
        sources[path.relative_to(REPORTS).as_posix()] = sha256_file(path)
        outcomes.extend(json.loads(path.read_text("utf-8"))["new_scores"])
    report = paired_report(records, outcomes)
    dest = folder / "scores.json"
    folder.mkdir(exist_ok=True, parents=True)
    write(dest, {**report, "inputs_sha256": sources})
    return dest
