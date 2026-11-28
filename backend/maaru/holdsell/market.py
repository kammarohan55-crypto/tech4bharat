"""Research-only KMV market outlooks and exact-label variety indices (F17 extensions)."""

from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from maaru.config import REPO_ROOT
from maaru.data.manifest import sha256_file
from maaru.holdsell import DEV_END, PROCESSED, REPORTS
from maaru.holdsell.advice import NoRelease
from maaru.holdsell.calibrate import BANDS, CAL_YEARS, MIN_CAL
from maaru.holdsell.index_v3 import MIN_HISTORY, OUTLIER_LOG, OUTLIER_WEEKS, crop_index, kmv_weekly
from maaru.holdsell.targets import MIN_WINDOW_WEEKS, QUANTILES, WINDOW_WEEKS, window_start

WEEK = pd.Timedelta(weeks=1)
YEAR_WEEKS = 52
QKEYS = [f"p{int(q * 100)}" for q in QUANTILES]


@lru_cache(maxsize=32)
def _check(path: Path, expected: str, size: int, modified: int):
    if sha256_file(path) != expected:
        raise NoRelease(f"Archived {path.name} fingerprint differs")


def verified(path: Path, snapshot: dict) -> Path:
    rel = path.relative_to(REPO_ROOT).as_posix()
    expected = {k.replace(chr(92), "/"): v for k, v in snapshot.items()}.get(rel)
    if not expected or not path.is_file():
        raise NoRelease(f"Restore the archived {path.name} for this release")
    stat = path.stat()
    _check(path, expected, stat.st_size, stat.st_mtime_ns)
    return path


@lru_cache(maxsize=8)
def _frames(daily_file: Path, index_file: Path, crop: str, issue: pd.Timestamp, vintage: str):
    daily = pd.read_parquet(daily_file, filters=[("crop", "=", crop), ("unit", "=", "Quintal")])
    daily = daily[(daily.date < issue) & (daily.available_at <= issue)]
    if daily.empty:
        raise NoRelease("No KMV observations for this crop")
    wk = kmv_weekly(daily)
    index = pd.read_parquet(index_file, filters=[("crop", "=", crop)])
    return wk, index[index.week < issue].set_index("week").log_index


def _inputs(run_id, crop):
    folder = REPORTS / run_id
    release = json.loads((folder / "release.json").read_text("utf-8"))
    weekly = release.get("weekly_refresh")
    if crop not in release["crops"] or not weekly:
        raise NoRelease("No dated weekly outlook for this crop")
    snap = json.loads((folder / "data_snapshot.json").read_text("utf-8"))
    daily = verified(REPO_ROOT / weekly["daily_file"], snap)
    index = verified(daily.with_name("index_storage_weekly_v3.parquet"), snap)
    c = release["crops"][crop]
    issue = pd.Timestamp(c["base_week"]) + WEEK
    wk, state = _frames(daily, index, crop, issue, run_id)
    return release, snap, wk, state, issue


def latest_id():
    return (REPORTS / "LATEST_RELEASE").read_text("utf-8").strip()


def member_price(wk, market, variety):
    group = wk[(wk.market == market) & (wk.variety == variety)]
    if group.empty:
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    price = np.log(group.set_index("week").price).sort_index().asfreq("W-MON")
    trailing = price.rolling(OUTLIER_WEEKS, min_periods=MIN_HISTORY).median().shift()
    return price.mask((price - trailing).abs() > OUTLIER_LOG)


def fitted_basis(basis, issue):
    earlier = basis.loc[: issue - WEEK]
    if earlier.empty or pd.isna(earlier.get(issue - WEEK, np.nan)):
        return None
    monthly = earlier.groupby(earlier.index.month).agg(["median", "count"])
    seasonal = monthly["median"].where(monthly["count"] >= MIN_HISTORY)
    deviations = earlier - earlier.index.month.map(seasonal).to_numpy(dtype=float)
    lag = deviations.shift()
    valid = deviations.notna() & lag.notna() & (earlier.index.to_series().diff() == WEEK)
    if valid.sum() < YEAR_WEEKS:
        return None
    x, y = lag[valid].to_numpy(), deviations[valid].to_numpy()
    denom = x @ x
    phi = float(np.clip(x @ y / denom, 0, 1)) if denom else 0.0
    return seasonal, phi, deviations.iloc[-1]


def projected(fit, issue, start):
    if fit is None:
        return np.nan
    seasonal, phi, last = fit
    weeks = pd.date_range(start, periods=WINDOW_WEEKS, freq="W-MON")
    lead = ((weeks - (issue - WEEK)) / WEEK).to_numpy(dtype=int)
    path = weeks.month.map(seasonal).to_numpy() + last * phi**lead
    return float(np.median(path))


def _corrections(pred, price, state):
    basis = (price - state).sort_index()
    end = pd.Timestamp(DEV_END)
    history = pred[(pred.target_end <= end) & (pred.target_end > end - pd.DateOffset(years=CAL_YEARS))]
    scores = {}
    for issue, group in history.groupby("issue"):
        fit = fitted_basis(basis, issue)
        if fit is None:
            continue
        for row in group.to_dict("records"):
            h = row["h"]
            start = window_start(issue, h)
            actual = price.reindex(pd.date_range(start, periods=WINDOW_WEEKS, freq="W-MON")).dropna()
            center = projected(fit, issue, start) + state.get(issue - WEEK, np.nan)
            if len(actual) < MIN_WINDOW_WEEKS or not np.isfinite(center):
                continue
            for lo, hi, level in BANDS:
                score = max(center + row[lo] - actual.median(), actual.median() - center - row[hi])
                if np.isfinite(score):
                    scores.setdefault((h, level), []).append(score)
    return {
        k: (max(0.0, sorted(s)[math.ceil((len(s) + 1) * k[1]) - 1]), len(s))
        for k, s in scores.items()
        if len(s) >= MIN_CAL
    }


@lru_cache(maxsize=128)
def market_result(run_id, crop, market, variety):
    release, snap, wk, state, issue = _inputs(run_id, crop)
    price = member_price(wk, market, variety)
    fit = fitted_basis(price - state, issue)
    if fit is None:
        raise NoRelease("Insufficient current market history")
    model = REPORTS / release["model_run"]
    devfile = model / "data_snapshot.json"
    if devfile.relative_to(REPO_ROOT).as_posix() in {k.replace(chr(92), "/") for k in snap}:
        verified(devfile, snap)
    devsnap = json.loads(devfile.read_text("utf-8"))
    dev_daily = verified(PROCESSED / "kmv_storage.parquet", devsnap)
    dev_index = verified(PROCESSED / "index_storage_weekly_v3.parquet", devsnap)
    cutoff = pd.Timestamp(DEV_END) + pd.Timedelta(days=1)
    dev_wk, dev_state = _frames(dev_daily, dev_index, crop, cutoff, release["model_run"])
    preds = pd.read_parquet(verified(model / "predictions.parquet", snap), filters=[("crop", "=", crop)])
    corr = _corrections(preds, member_price(dev_wk, market, variety), dev_state)
    rows = []
    for window in release["crops"][crop]["windows"]:
        h = window["h"]
        shift = projected(fit, issue, pd.Timestamp(window["window_start"]))
        if not np.isfinite(shift) or (h, 0.8) not in corr or (h, 0.5) not in corr:
            continue
        outer, n = corr[h, 0.8]
        inner, _ = corr[h, 0.5]
        bounds = np.log([window[k] for k in QKEYS]) + shift + [-outer, -inner, 0, inner, outer]
        bounds[0], bounds[-1] = min(bounds[:2]), max(bounds[-2:])
        rows.append(
            {
                "h": h,
                "start": window["window_start"],
                "end": window["window_end"],
                "cal_n": n,
                **dict(zip(QKEYS, np.exp(bounds).round().astype(int).tolist(), strict=True)),
            }
        )
    return {
        "release": run_id,
        "crop": crop,
        "market": market,
        "variety": variety,
        "base_week": str((issue - WEEK).date()),
        "research_only": True,
        "interval_level": BANDS[0][2],
        "windows": rows,
    }


@lru_cache(maxsize=24)
def market_options(run_id, crop):
    _, _, wk, _, issue = _inputs(run_id, crop)
    last = wk[(wk.week == issue - WEEK) & wk.variety.ne("")].sort_values(["market", "variety"])
    return {"release": run_id, "members": last[["market", "variety"]].to_dict("records")}


@lru_cache(maxsize=64)
def variety_result(run_id, crop, variety):
    _, _, wk, _, issue = _inputs(run_id, crop)
    members = wk[wk.variety == variety]
    if members.empty or not variety:
        raise NoRelease("No exact variety match")
    idx = crop_index(members)
    last = idx[idx.week == issue - WEEK].dropna(subset=["log_index"])
    if last.empty:
        raise NoRelease("Insufficient market coverage for this variety")
    r = last.iloc[0]
    return {
        "release": run_id,
        "crop": crop,
        "variety": variety,
        "week": str(r.week.date()),
        "inr_q": round(float(np.exp(r.log_index))),
        "markets": int(r.members),
        "source": "S21 KMV",
    }
