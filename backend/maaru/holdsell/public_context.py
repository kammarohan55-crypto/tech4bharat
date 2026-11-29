"""Dated official contacts, storage policy guards and historical event comparisons."""

from datetime import datetime, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import yaml

from maaru.config import REPO_ROOT
from maaru.holdsell import DEV_END, PROCESSED
from maaru.holdsell.targets import WINDOW_WEEKS

IST = ZoneInfo("Asia/Kolkata")
CONFIG = REPO_ROOT / "config/storage_public.yaml"
GUARD_WEEKS = 8  # F17_PROTOCOL §5


@lru_cache(maxsize=1)
def directory():
    return yaml.safe_load(CONFIG.read_text("utf-8"))


def events_for(crop, as_of):
    if as_of.tzinfo is None:
        raise ValueError("Specify a timezone for the announcement cutoff")
    result = []
    day = as_of.astimezone(IST).date()
    for event in directory()["policy_events"]:
        announced = datetime.fromisoformat(event["announced"])
        if announced > as_of or crop not in [*event["crops"], *event["related"]]:
            continue
        active = crop in event["crops"] and day < announced.date() + timedelta(weeks=GUARD_WEEKS)
        result.append({**event, "active_guard": active, "direct": crop in event["crops"]})
    return result


def policy_guards(crop, as_of):
    return ["policy_notification"] if any(e["active_guard"] for e in events_for(crop, as_of)) else []


def central_pool(crop):
    """Latest archived national observation. Rice stocks are regional context for paddy."""
    import json

    grain = {"paddy": "rice", "wheat": "wheat"}.get(crop)
    if grain is None:
        return None
    path = REPO_ROOT / "reports/data/public_context/stocks.json"
    if not path.is_file():
        return None
    history = json.loads(path.read_text("utf-8"))
    row = history["records"][-1]
    return {
        "grain": grain,
        "as_of": row["as_of"],
        "lakh_tonnes": row[grain],
        "observed_at": history["observed_at"],
        "published_at": history["historical_published_at"],
        "url": history["quarterly_source"],
    }


def change(index, monday):
    # Base = the last full week BEFORE the news week (monday - 2 weeks). The news week (monday - 1 week)
    # already holds post-announcement days, so using it would hide part of the reaction. Prior years use
    # the same offset, so the seasonal comparison is like for like.
    base = index.get(monday - pd.Timedelta(weeks=2), np.nan)
    observed = index.reindex(pd.date_range(monday, periods=WINDOW_WEEKS, freq="W-MON")).dropna()
    if len(observed) != WINDOW_WEEKS or not np.isfinite(base):
        return None
    return float(observed.median() - base)


def event_studies(index):
    """First full week after news. Seasonal counterfactual uses only comparable prior years."""
    records = []
    for event in directory()["policy_events"]:
        notification = pd.Timestamp(event["announced"]).tz_localize(None).normalize()
        for crop in [*event["crops"], *event["related"]]:
            prices = index[index.crop == crop].set_index("week").log_index.sort_index()
            prices = prices[(prices.index + pd.Timedelta(days=6)) <= pd.Timestamp(DEV_END)]
            monday = notification + pd.Timedelta(days=7 - notification.weekday())
            actual = change(prices, monday)
            prior = [
                change(prices, m)
                for m in prices.index
                if m.isocalendar().week == monday.isocalendar().week
                and m.year < monday.year
                and m + pd.Timedelta(weeks=4) <= notification
            ]
            valid = [value for value in prior if value is not None]
            b1 = float(np.median(valid)) if valid else None
            records.append(
                {
                    "event": event["id"],
                    "crop": crop,
                    "direct": crop in event["crops"],
                    "source": event["url"],
                    "first_week": str(monday.date()),
                    "prior_years": len(valid),
                    "actual_log_change": actual,
                    "seasonal_log_change": b1,
                    "excess_log_change": actual - b1 if actual is not None and b1 is not None else None,
                }
            )
    return records


def write_studies():
    import json

    from maaru.backtest.provenance import write_provenance

    source = PROCESSED / "index_storage_weekly_v3.parquet"
    folder = (
        REPO_ROOT / "reports" / "storage" / (datetime.now(IST).strftime("%Y%m%dT%H%M%S%z_policy_studies"))
    )
    folder.mkdir(parents=True)
    records = event_studies(pd.read_parquet(source))
    (folder / "results.json").write_text(json.dumps(records, indent=2, allow_nan=False), "utf-8")
    write_provenance(
        folder,
        {
            "interpretation": "Curated with hindsight. Descriptive association.",
            "end": DEV_END,
            "window_weeks": WINDOW_WEEKS,
        },
        [source, CONFIG],
    )
    return folder
