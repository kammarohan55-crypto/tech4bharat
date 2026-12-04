"""Refresh the published F17 ensemble from dated, immutable KMV reports."""

from __future__ import annotations

import calendar
import gzip
import json
import os
import re
import sqlite3
import subprocess
import sys
from collections import Counter
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
from zoneinfo import ZoneInfo

import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import yaml

from maaru.config import REPO_ROOT
from maaru.data import kmv
from maaru.data.crops import storage_crops
from maaru.data.manifest import Manifest, sha256_file
from maaru.holdsell import KMV, PROCESSED, REPORTS
from maaru.holdsell.advice import release as latest_release

WORK = REPO_ROOT / "data/interim/f17_weekly"
RAW = REPO_ROOT / "data/raw/kmv_weekly"
ZONE = ZoneInfo("Asia/Kolkata")
REVIEWS = REPO_ROOT / "config/kmv_weekly_revisions.yaml"
IDENTITY = ["date", "market", "variety", "grade", "unit"]
REVISION_SCOPE = ["date", "market", "variety", "unit"]
REVISION_VALUES = ["grade", "district", "arrivals", "min_price", "max_price", "modal_price"]


def monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _report(body: bytes, crop: str, name: str, period: pd.Period, today: date) -> pd.DataFrame:
    title = rf"Commodity Wise Daily Report For\s+{calendar.month_name[period.month]}\s*--\s*{period.year}"
    text = body.decode("utf-8", errors="replace")
    if not re.search(title + rf"\s+Commodity\s+{re.escape(name)}\s*<", text, re.I):
        raise kmv.KmvError(f"KMV returned the wrong report for {name} {period}")
    frame = kmv.parse(body, crop, name)
    if frame.empty:
        if not re.search(r">\s*No Records Found\s*<", text, re.I):
            raise kmv.KmvError(f"Unrecognised empty KMV report for {name} {period}")
        return frame
    if not frame["date"].dt.to_period("M").eq(period).all():
        raise kmv.KmvError(f"Invalid dates in {name} {period}")
    return frame[frame["available_at"] <= pd.Timestamp(today)]


def fetch_recent(first: pd.Period, today: date, log=print):
    periods = pd.period_range(first, pd.Period(today, "M"), freq="M")
    manifest = Manifest()
    pages, frames = [], {}
    session = None
    try:
        for crop in storage_crops():
            for name in crop.get("kmv_names", []):
                slug = re.sub(r"[^a-z0-9]+", "_", name.lower())
                for period in periods:
                    path = RAW / today.isoformat() / crop["key"] / slug / f"{period}.html.gz"
                    if path.is_file():
                        body = gzip.decompress(path.read_bytes())
                    else:
                        if session is None:
                            session = kmv.Session()
                        body = session.month(name, period.year, period.month)
                    frame = _report(body, crop["key"], name, period, today)
                    if not path.exists():
                        path.parent.mkdir(parents=True, exist_ok=True)
                        with NamedTemporaryFile(dir=path.parent, delete=False) as f:
                            f.write(gzip.compress(body, mtime=0))
                        Path(f.name).replace(path)
                    entry = manifest.add(
                        path,
                        source_id="S21",
                        url_or_page=kmv.sources()["kmv"]["date_wise_report"],
                        rows=len(frame),
                        notes=f"Weekly KMV {name} {period} AllMarkets, observed {today}",
                    )
                    pages.append({"path": entry["path"], "sha256": entry["sha256"], "rows": len(frame)})
                    frames[(crop["key"], name, period)] = frame
                log(f"Checked {crop['key']}/{name} through {periods[-1]}")
    finally:
        if session:
            session.close()
    return pages, frames


def _scoped_rows(frame: pd.DataFrame, scope: dict) -> Counter:
    if frame.empty:
        return Counter()
    selected = frame
    for field, value in scope.items():
        selected = selected[selected[field] == value]
    return Counter(selected[REVISION_VALUES].itertuples(index=False, name=None))


def merge_months(
    base: Path, dest: Path, frames: dict, first: pd.Period, today: date, reviews=()
) -> list[dict]:
    """Stream the full handoff through unchanged outside the fetched crop/commodity/month partitions."""
    source = pq.ParquetFile(base)
    schema = source.schema_arrow
    available = {
        key: Counter(frame[IDENTITY].fillna("").itertuples(index=False, name=None))
        for key, frame in frames.items()
        if not frame.empty
    }
    matches = []
    for review in reviews:
        day = pd.Timestamp(review["trade_date"])
        key = review["crop"], review["commodity"], day.to_period("M")
        if key not in frames or frames[key].empty or today < date.fromisoformat(review["confirmed_on"]):
            continue
        scope = {"date": day, **{field: review[field] for field in REVISION_SCOPE[1:]}}
        after = review["after"]
        expected = Counter([tuple(after[field] for field in REVISION_VALUES)]) if after else Counter()
        if _scoped_rows(frames[key], scope) == expected:
            matches.append((key, scope, review, Counter()))

    fields = ["crop", "kmv_commodity", *IDENTITY]
    if matches:
        fields.extend(REVISION_VALUES[1:])
    applied = []
    with NamedTemporaryFile(dir=dest.parent, delete=False) as f:
        temp = Path(f.name)
    try:
        with pq.ParquetWriter(temp, schema) as writer:
            for batch in source.iter_batches(batch_size=65536):
                table = pa.Table.from_batches([batch], schema=schema)
                boundary = pa.scalar(first.start_time, type=schema.field("date").type)
                historical = pc.less(table["date"], boundary)
                recent = table.filter(pc.invert(historical)).select(fields).to_pandas()
                if not recent.empty:
                    recent["period"] = recent["date"].dt.to_period("M")
                    for key, old in recent.groupby(["crop", "kmv_commodity", "period"]):
                        available.setdefault(key, Counter()).subtract(
                            old[IDENTITY].fillna("").itertuples(index=False, name=None)
                        )
                        for revised_key, scope, _, old_rows in matches:
                            if key == revised_key:
                                old_rows.update(_scoped_rows(old, scope))
                keep = table.filter(historical)
                if len(keep):
                    writer.write_table(keep)
            for key, scope, review, old_rows in matches:
                # A whole report can be revised, but only one exact prior row may be
                # removed under each review. Reconcile counts across all Arrow batches.
                before = review["before"]
                identity = tuple(before["grade"] if field == "grade" else scope[field] for field in IDENTITY)
                expected = Counter([tuple(before[field] for field in REVISION_VALUES)])
                counts = available.get(key, Counter())
                if counts[identity] == -1 and old_rows == expected:
                    counts[identity] = 0
                    applied.append(review)
            for key, counts in available.items():
                if any(count < 0 for count in counts.values()):
                    raise kmv.KmvError(f"Refreshed report would remove recorded market rows: {key}")
            nonempty = [frame for frame in frames.values() if not frame.empty]
            latest = max((frame["date"].max().date() for frame in nonempty), default=date.min)
            if latest < monday(today) - timedelta(weeks=1):
                raise kmv.KmvError("No KMV data from the most recently completed week or later")
            for frame in nonempty:
                writer.write_table(pa.Table.from_pandas(frame, schema=schema, preserve_index=False))
        temp.replace(dest)
    finally:
        temp.unlink(missing_ok=True)
    return applied


def prepare(current: dict, today: date, log=print) -> Path:
    previous = current.get("weekly_refresh", {})
    base = REPO_ROOT / previous["daily_file"] if previous else PROCESSED / KMV.name
    parent_sha = sha256_file(base)
    if previous and parent_sha != previous["daily_sha256"]:
        raise ValueError("Daily KMV snapshot differs from the previously published issue")
    last_date = pq.read_table(base, columns=["date"])["date"]
    last_period = pd.Period(pc.max(last_date).as_py(), "M")
    first = min(last_period, pd.Period(today, "M") - 1)
    pages, frames = fetch_recent(first, today, log)
    folder = WORK / today.isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    daily = folder / KMV.name
    reviews = yaml.safe_load(REVIEWS.read_text("utf-8"))
    applied = merge_months(base, daily, frames, first, today, reviews)
    source = {
        "week": monday(today).isoformat(),
        "observed_on": today.isoformat(),
        "base_week": (monday(today) - timedelta(weeks=1)).isoformat(),
        "daily_file": daily.relative_to(REPO_ROOT).as_posix(),
        "parent_file": base.relative_to(REPO_ROOT).as_posix(),
        "daily_sha256": sha256_file(daily),
        "parent_sha256": parent_sha,
        "pages": pages,
        "reviewed_revisions": applied,
    }
    (folder / "source.json").write_text(json.dumps(source, indent=2), "utf-8")
    return folder


def refresh() -> None:
    today = datetime.now(ZONE).date()
    # Resolve the four changing paths inside one worker. It owns the lock through publication,
    # including if its launching terminal exits early.
    env = {**os.environ, "MAARU_F17_DATA_DIR": str(WORK / today.isoformat())}
    subprocess.run(
        [sys.executable, "-m", "maaru.holdsell.refresh", today.isoformat()],
        env=env,
        cwd=REPO_ROOT,
        check=True,
    )


def refresh_week(today: date, log=print) -> str:
    from maaru.holdsell.issue import publish_pointer

    WORK.mkdir(parents=True, exist_ok=True)
    # SQLite releases this OS lock on process exit, including a crash or a cancelled job.
    with closing(sqlite3.connect(WORK / "refresh.sqlite", timeout=1)) as lock:
        lock.execute("BEGIN IMMEDIATE")
        current = latest_release()
        archives = sorted((REPORTS / "live").glob("????-??-??.txt"))
        week = monday(today).isoformat()
        if archives and archives[-1].stem > week:
            raise ValueError("Published issue is in the future; check the system date")
        if archives:
            run_id = archives[-1].read_text("utf-8").strip()
            last_weekly = json.loads((REPORTS / run_id / "release.json").read_text("utf-8"))
            if archives[-1].stem == week:
                if "weekly_refresh" in last_weekly:
                    from maaru.holdsell.live import score_archives

                    score_archives()
                if current["issued_at"] < last_weekly["issued_at"]:
                    publish_pointer(REPORTS / "LATEST_RELEASE", run_id)
                return f"Already published for {week}: {run_id}"
            current = last_weekly
        model = current["model_run"]
        if current.get("kind") != "ensemble":
            raise ValueError("Latest release does not reference the frozen ensemble")
        for name in ("predictions_raw.parquet", "predictions.parquet"):
            if not (REPORTS / model / name).is_file():
                raise FileNotFoundError(f"Restore {model}/{name} before refreshing")
        if KMV.parent != WORK / today.isoformat():
            raise ValueError("Use the hold refresh command to select the weekly snapshot")
        prepare(current, today, log)
        return publish(model)


def publish(model: str):
    from maaru.holdsell import INDEX, context_features, issue, live, run

    source = json.loads((KMV.parent / "source.json").read_text("utf-8"))
    run.build_all(rebuild_kmv=False)
    past, _ = live.score_archives()
    archives = sorted((REPORTS / "live").glob("????-??-??.txt"))
    feedback = live.build_report(
        archives, past, pd.read_parquet(INDEX), date.fromisoformat(source["observed_on"]), sha256_file(INDEX)
    )
    print("Rebuilding weekly features from the historical index and context data", flush=True)
    row_count = len(run.feature_rows(refresh=True))
    print(f"Built {row_count:,} feature rows. Publishing the ensemble outlook", flush=True)
    summary = json.loads((REPORTS / model / "summary_forecast.json").read_text("utf-8"))
    cfg = yaml.safe_load((REPORTS / model / "config.yaml").read_text("utf-8"))
    features = summary["lgbm_features"]
    prior_files = [m.with_suffix(".scores.json") for m in archives]
    feedback_snapshot = {
        "index_sha256": feedback["index_sha256"],
        "prior_score_sha256": sha256_file(prior_files[-1]) if prior_files else None,
        "slices": feedback["slices"],
    }
    run_id = issue.release(
        features,
        context_features.MONOTONE,
        model,
        kind="ensemble",
        components=cfg["features"],
        driver_features=features,
        weekly={**{k: v for k, v in source.items() if k != "pages"}, "feedback": feedback_snapshot},
        feedback=feedback["slices"],
        live_residuals=[
            {**s["calibration"], "cutoff": s["week"]}
            for s in [*past, *feedback["new_scores"]]
            if "calibration" in s
        ],
    )
    live.score_archives()
    return run_id


def score():
    from maaru.holdsell.live import score_archives

    WORK.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(WORK / "refresh.sqlite", timeout=1)) as lock:
        lock.execute("BEGIN IMMEDIATE")
        _, report = score_archives()
        return (
            f"{report['matured']} matured, {report['pending']} pending ({report['observed_on']})"
            if report
            else "No archived weekly releases"
        )


if __name__ == "__main__":
    print(refresh_week(date.fromisoformat(sys.argv[1])), flush=True)
