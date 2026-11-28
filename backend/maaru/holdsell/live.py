"""Prospective weekly scoring against first-observed KMV index vintages (F17 live protocol)."""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import asdict
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from maaru.config import REPO_ROOT
from maaru.data.manifest import sha256_file
from maaru.holdsell import INDEX, REPORTS
from maaru.holdsell.decide import Costs, gain
from maaru.holdsell.evaluate import QCOLS, fp_b1
from maaru.holdsell.targets import MIN_WINDOW_WEEKS, QUANTILES, WINDOW_WEEKS, pinball

PRICE_KEYS = ("p10", "p25", "p50", "p75", "p90")
V4_START = "2026-12-01"
GAMMA = 0.005
KILL_WEEKS = 26
MARKET_ZONE = ZoneInfo("Asia/Kolkata")


def read(path):
    return json.loads(path.read_text("utf-8"))


def write(path, value):
    from maaru.holdsell.issue import publish_pointer

    publish_pointer(path, json.dumps(value, indent=1, sort_keys=True, allow_nan=False) + "\n")


def price_vector(log_prices):
    values = np.round(np.exp(log_prices))
    if not np.isfinite(values).all() or (values <= 0).any():
        raise ValueError("Missing or invalid prospective forecast")
    return values.tolist()


def nested(q):
    median = q["q0.5"]
    lower = min(q["q0.25"], median)
    upper = max(q["q0.75"], median)
    return np.array([min(q["q0.1"], lower), lower, median, upper, max(q["q0.9"], upper)])


def baselines(rows, issue):
    train = rows[(rows.target_end < issue) & rows.y.notna()]
    test = rows[rows.issue == issue][["crop", "h", "issue", "base_log"]]
    pred = fp_b1(train, test)
    prices = pred[QCOLS].to_numpy() + pred.base_log.to_numpy()[:, None]
    return {(r.crop, int(r.h)): price_vector(p) for r, p in zip(test.itertuples(), prices, strict=True)}


def snapshot_entry(run, name):
    manifest = read(REPORTS / run / "data_snapshot.json")
    matches = [
        (Path(k.replace("\\", "/")), v)
        for k, v in manifest.items()
        if Path(k.replace("\\", "/")).name == name
    ]
    if len(matches) != 1:
        raise ValueError(f"Expected one archived {name} in {run}")
    rel, digest = matches[0]
    return REPO_ROOT / rel, digest


def archived_input(run, name):
    path, digest = snapshot_entry(run, name)
    if sha256_file(path) != digest:
        raise ValueError(f"Fingerprint mismatch for {path.name}")
    return path, digest


def pilot_baselines(run, rel, today):
    """One pre-outcome reconstruction from the pilot's original, fingerprinted feature cache."""
    sidecar = REPORTS / "live" / f"{run}.b1.json"
    digest = sha256_file(REPORTS / run / "release.json")
    if sidecar.exists():
        saved = read(sidecar)
        _, features_sha = snapshot_entry(run, "features_storage_v3.parquet")
        earliest = min(w["window_start"] for c in rel["crops"].values() for w in c["windows"])
        if (
            saved["release_sha256"] != digest
            or saved["features_sha256"] != features_sha
            or saved["frozen_on"] >= earliest
        ):
            raise ValueError("Pilot provenance changed after B1 freeze")
        return saved["forecasts"]
    if min(w["window_start"] for c in rel["crops"].values() for w in c["windows"]) <= today.isoformat():
        raise ValueError("Too late to freeze the pilot seasonal comparator")
    path, feature_digest = archived_input(run, "features_storage_v3.parquet")
    week = pd.Timestamp(rel["weekly_refresh"]["week"])
    b1 = baselines(pd.read_parquet(path), week)
    forecasts = {
        crop: {str(w["h"]): b1[crop, w["h"]] for w in c["windows"]} for crop, c in rel["crops"].items()
    }
    write(
        sidecar,
        {
            "release_sha256": digest,
            "features_sha256": feature_digest,
            "frozen_on": today.isoformat(),
            "forecasts": forecasts,
        },
    )
    return forecasts


def seasonal_choice(crop, week, base, windows):
    from maaru.holdsell.gates import central_costs
    from maaru.holdsell.storage_rules import storage_rules

    if week.isoformat() < V4_START or week.day > 7 or crop not in {"dry_chillies", "onion", "potato"}:
        return None
    if crop == "onion" and week.month not in range(4, 8):
        return None
    costs = central_costs(crop)
    rule = storage_rules()[crop]
    choices = []
    for w in windows:
        h = w["h"]
        _, p25, median, _, _ = w["b1"]
        if not rule.blocks(h, week.month) and gain(p25, base, h, costs) > 0:
            choices.append((gain(median, base, h, costs), -h))
    h = -max(choices)[1] if choices else None
    return {"h": h, "base": base, "costs": asdict(costs)}


def metrics(log_actual, prices):
    predicted = np.log(prices)
    return {
        "pinball": float(np.mean(pinball(log_actual, predicted, np.array(QUANTILES)))),
        "median_abs_log_error": abs(float(log_actual - predicted[2])),
        "covered80": bool(predicted[0] <= log_actual <= predicted[4]),
        "covered50": bool(predicted[1] <= log_actual <= predicted[3]),
    }


def score_window(series, w, observed, issued):
    start, end = pd.Timestamp(w["window_start"]), pd.Timestamp(w["window_end"])
    if issued >= start.date() or observed <= end.date():
        return None
    weeks = pd.date_range(start, periods=WINDOW_WEEKS, freq="W-MON")
    if start.weekday() or end != weeks[-1] + pd.Timedelta(days=6):
        raise ValueError("Invalid sale window in release")
    obs = series.reindex(weeks).dropna()
    if len(obs) < MIN_WINDOW_WEEKS:
        return None
    actual = float(obs.median())
    result = {
        "actual_log": actual,
        "weeks_observed": len(obs),
        "model": metrics(actual, [w[k] for k in PRICE_KEYS]),
        "b1": metrics(actual, w["b1"]),
    }
    if "lightgbm" in w:
        result["lightgbm"] = metrics(actual, w["lightgbm"])
    if "raw_log_prices" in w:
        result["calibration"] = {
            **dict(zip(QCOLS, w["raw_log_prices"], strict=True)),
            "y": actual,
            "vol13": w["calibration_scale"],
            "h": w["h"],
            "target_end": w["window_end"],
        }
    return result


def controls(scores):
    """Replay delayed observations deterministically, keeping a tripped switch off."""
    slices, paired = {}, defaultdict(dict)
    for s in sorted(scores, key=lambda r: (r["observed_on"], r["week"], r["crop"], r["h"])):
        key = f"{s['crop']}/{s['h']}"
        c = slices.setdefault(key, {"alpha80": 0.2, "alpha50": 0.5, "disabled": False, "n": 0})
        c["n"] += 1
        for band, target in (("80", 0.2), ("50", 0.5)):
            missed = not s["model"]["covered" + band]
            c["alpha" + band] = float(np.clip(c["alpha" + band] + GAMMA * (target - missed), 0, 1))
        history = paired[key]
        week = pd.Timestamp(s["week"])
        history[week] = s["model"]["pinball"] - s["b1"]["pinball"]
        # Delayed observations can close a gap in an earlier 26-week block.
        if not c["disabled"] and len(history) >= KILL_WEEKS:
            for end in pd.date_range(week, periods=KILL_WEEKS, freq="W-MON"):
                if end not in history:
                    continue
                span = pd.date_range(end=end, periods=KILL_WEEKS, freq="W-MON")
                if all(w in history for w in span) and sum(history[w] for w in span) > 0:
                    c.update(disabled=True, disabled_on=s["observed_on"])
                    break
    return slices


def build_report(archives, past, index, observed, index_sha):
    groups = {crop: g.set_index("week").log_index for crop, g in index.groupby("crop")}
    known = {(s["week"], s["crop"], s["h"]) for s in past}
    new, pending, insufficient, excluded, decisions = [], 0, 0, 0, []
    by_key = {(s["week"], s["crop"], s["h"]): s for s in past}
    for marker in archives:
        run = marker.read_text("utf-8").strip()
        rel = read(REPORTS / run / "release.json")
        issued = pd.Timestamp(rel["issued_at"]).tz_convert("Asia/Kolkata").date()
        if issued > observed:
            continue
        pilot = {}
        if any("b1" not in w for c in rel["crops"].values() for w in c["windows"]):
            pilot = pilot_baselines(run, rel, datetime.now(MARKET_ZONE).date())
        for crop, c in rel["crops"].items():
            for w in c["windows"]:
                key = (marker.stem, crop, w["h"])
                if key in known:
                    continue
                if issued.isoformat() >= w["window_start"]:
                    excluded += 1
                    continue
                if pilot:
                    w = {**w, "b1": pilot[crop][str(w["h"])]}
                result = score_window(groups.get(crop, pd.Series(dtype=float)), w, observed, issued)
                if result is None:
                    if observed.isoformat() > w["window_end"]:
                        insufficient += 1
                    else:
                        pending += 1
                    continue
                row = dict(
                    week=marker.stem,
                    crop=crop,
                    h=w["h"],
                    release=run,
                    observed_on=observed.isoformat(),
                    index_sha256=index_sha,
                    **result,
                )
                new.append(row)
                by_key[key] = row
            choice = c.get("v4_seasonal")
            if choice is not None:
                h = choice["h"]
                chosen = by_key.get((marker.stem, crop, h))
                if h is None or chosen is not None:
                    net = (
                        gain(np.exp(chosen["actual_log"]), choice["base"], h, Costs(**choice["costs"]))
                        if h
                        else 0
                    )
                    decisions.append(
                        {"week": marker.stem, "crop": crop, "h": h, "scenario_gain_per_q": float(net)}
                    )
    all_scores = [*past, *new]
    comparisons = defaultdict(list)
    for s in all_scores:
        if s["week"] >= V4_START and "lightgbm" in s:
            comparisons[f"{s['crop']}/{s['h']}"].append(s)
    v4 = {
        key: {
            "n": len(rows),
            **{
                model: {m: float(np.mean([s[model][m] for s in rows])) for m in rows[0][model]}
                for model in ("model", "lightgbm", "b1")
            },
        }
        for key, rows in comparisons.items()
    }
    economics = {}
    for crop in sorted({d["crop"] for d in decisions}):
        group = [d for d in decisions if d["crop"] == crop]
        gains = [d["scenario_gain_per_q"] for d in group]
        holds = [d["scenario_gain_per_q"] for d in group if d["h"] is not None]
        economics[crop] = {
            "decisions": len(group),
            "holds": len(holds),
            "mean": float(np.mean(gains)),
            "median": float(np.median(gains)),
            "false_hold_share": sum(x < 0 for x in holds) / len(holds) if holds else None,
        }
    return {
        "observed_on": observed.isoformat(),
        "index_sha256": index_sha,
        "new_scores": new,
        "matured": len(all_scores),
        "pending": pending,
        "mature_insufficient_data": insufficient,
        "excluded_late": excluded,
        "slices": controls(all_scores),
        "v4": v4,
        "seasonal_decisions": decisions,
        "seasonal_summary": economics,
    }


def score_archives():
    """Run under the weekly SQLite writer lock. Each outcome is stored in exactly one vintage."""
    markers = sorted((REPORTS / "live").glob("????-??-??.txt"))
    past = []
    report = None
    previous_sha = None
    for i, marker in enumerate(markers):
        dest = marker.with_suffix(".scores.json")
        run = marker.read_text("utf-8").strip()
        release_path = REPORTS / run / "release.json"
        rel = read(release_path)
        info = rel["weekly_refresh"]
        day = date.fromisoformat(info["observed_on"])
        today = datetime.now(MARKET_ZONE).date()
        if (
            info["week"] != marker.stem
            or (day - timedelta(days=day.weekday())).isoformat() != marker.stem
            or day > today
        ):
            raise ValueError("Archive marker and observation date disagree")
        _, digest = snapshot_entry(run, INDEX.name)
        sidecar = REPORTS / "live" / f"{run}.b1.json"
        if any("b1" not in w for c in rel["crops"].values() for w in c["windows"]):
            pilot_baselines(run, rel, today)
        provenance = {
            "release": run,
            "release_sha256": sha256_file(release_path),
            "observed_on": day.isoformat(),
            "index_sha256": digest,
            "previous_score_sha256": previous_sha,
            "pilot_b1_sha256": sha256_file(sidecar) if sidecar.exists() else None,
        }
        if dest.exists():
            report = read(dest)
            if any(k not in report or report[k] != v for k, v in provenance.items()):
                raise ValueError(f"Archived scoring inputs changed for {marker.stem}")
        else:
            path, digest = archived_input(run, INDEX.name)
            report = build_report(markers[: i + 1], past, pd.read_parquet(path), day, digest)
            report.update(provenance)
            feedback = info.get("feedback")
            if feedback and (
                feedback["prior_score_sha256"] != previous_sha
                or feedback["index_sha256"] != digest
                or feedback["slices"] != report["slices"]
            ):
                raise ValueError("Weekly feedback does not match the scoring vintage")
            write(dest, report)
        previous_sha = sha256_file(dest)
        past.extend(report["new_scores"])
    return past, report
