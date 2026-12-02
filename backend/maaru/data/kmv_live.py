"""Today's mandi prices from Krishi Marata Vahini (S21), the second price source next to data.gov.in (D89).

KMV is the Karnataka State Agricultural Marketing Board's own date-wise APMC report. APMCs report there
first, so it is often a day or more fresher than the data.gov.in feed (Kolar tomato on 30 Nov 2026: KMV had
that day's price and 11,250 quintals of arrivals; data.gov.in's newest Kolar row was 26 Nov). The commercial
"daily price" websites we looked at republish Agmarknet, often days late while labelled "today", so they are
not used.

Rules (golden rules 1, 2, 9):
- one polite request per (commodity, month) page (`kmv.min_interval_s`), at most every
  `kmv.live_cache_minutes` per page; the previous month is read too while today is within
  `live_prices.lookback_days` of the 1st;
- every page is saved raw and registered in data/manifest.json;
- only rows priced per quintal are used, exactly as reported; nothing is converted or filled in;
- any failure (network, timeout, changed form) gives no KMV rows and a reason: the app then shows data.gov.in
  alone and says KMV could not be reached. A failed commodity is not retried for `RETRY_AFTER_S`.
"""

from __future__ import annotations

import gzip
import logging
import os
import re
import threading
import time
from datetime import UTC, date, datetime, timedelta

import pandas as pd
import yaml

from maaru.config import REPO_ROOT, get_assumption

SOURCE = {
    "id": "S21",
    "en": "Krishi Marata Vahini (Karnataka State Agricultural Marketing Board)",
    "kn": "ಕೃಷಿ ಮಾರಾಟ ವಾಹಿನಿ (ಕರ್ನಾಟಕ ರಾಜ್ಯ ಕೃಷಿ ಮಾರಾಟ ಮಂಡಳಿ)",
}
RETRY_AFTER_S = 15 * 60
log = logging.getLogger(__name__)
_LOCK = threading.Lock()  # one KMV conversation at a time (politeness), shared by every request thread
_PAGES: dict[tuple[str, int, int], tuple[float, str, pd.DataFrame]] = {}  # (name, y, m) -> (t, fetched, rows)
_FAILED: dict[str, tuple[float, str]] = {}  # KMV name -> (t, reason)


def _cfg() -> dict:
    from maaru.data.context import sources

    return sources()["kmv"]


def report_url() -> str:
    return str(_cfg()["date_wise_report"])


def kmv_map() -> dict[str, list[str]]:
    """data.gov.in commodity name -> KMV commodity names, from the hand-checked lists: main crops
    (config/crops.yaml), "More crops" (config/sell_crops.yaml) and storable crops
    (config/storage_crops.yaml)."""
    out: dict[str, list[str]] = {}
    for c in yaml.safe_load((REPO_ROOT / "config" / "crops.yaml").read_text("utf-8"))["advisory_crops"]:
        if c.get("kmv"):
            out[c["name"]] = list(c["kmv"])
    sell = yaml.safe_load((REPO_ROOT / "config" / "sell_crops.yaml").read_text("utf-8"))["groups"]
    for items in sell.values():
        for c in items:
            if c.get("kmv"):
                out.setdefault(c["name"], list(c["kmv"]))
    from maaru.data.crops import storage_crops

    for c in storage_crops():
        for n in c.get("names", []):
            if c.get("kmv_names"):
                out.setdefault(n, list(c["kmv_names"]))
    return out


def names_for(commodity: str) -> list[str]:
    m = {k.lower(): v for k, v in kmv_map().items()}
    return m.get(commodity.strip().lower(), [])


def _months(today: date) -> list[tuple[int, int]]:
    out = [(today.year, today.month)]
    if today.day <= int(get_assumption("live_prices.lookback_days").value):
        prev = today.replace(day=1) - timedelta(days=1)
        out.append((prev.year, prev.month))
    return out


def _all_cached(names: list[str], months: list[tuple[int, int]], today: date) -> bool:
    """True when every page is fresh in the cache, or its commodity is in its failure pause."""
    ttl, now = 60 * float(_cfg()["live_cache_minutes"]), time.monotonic()
    for n in names:
        failed = _FAILED.get(n)
        if failed and now - failed[0] < RETRY_AFTER_S:
            continue
        for y, m in months:
            hit = _PAGES.get((n, y, m))
            if hit is None or ((y, m) == (today.year, today.month) and now - hit[0] >= ttl):
                return False
    return True


def _fetch(
    names: list[str], months: list[tuple[int, int]], today: date
) -> tuple[list[pd.DataFrame], str | None]:
    """Pages not in the cache are fetched in one KMV session. Returns the frames and the first error, if
    any."""
    from maaru.data.context import save_raw
    from maaru.data.kmv import Session, parse

    ttl = 60 * float(_cfg()["live_cache_minutes"])
    now = time.monotonic()
    frames, need, stale, error = [], [], {}, None
    for n in names:
        paused = _FAILED.get(n)
        paused = paused if paused and now - paused[0] < RETRY_AFTER_S else None
        if paused:
            error = paused[1]
        for y, m in months:
            hit = _PAGES.get((n, y, m))
            fresh = hit and ((y, m) != (today.year, today.month) or now - hit[0] < ttl)
            if fresh or (hit and paused):  # a paused commodity still shows what was read (rows carry dates)
                frames.append(hit[2])
            elif not paused:
                need.append((n, y, m))
                if hit:
                    stale[(n, y, m)] = hit[2]
    if not need:
        return frames, error
    session = None
    done: set[tuple[str, int, int]] = set()
    try:
        session = Session(timeout=float(_cfg()["live_timeout_s"]))
        for n, y, m in need:
            body = session.month(n, y, m, waits=())
            df = parse(body, n.lower(), n)
            _PAGES[(n, y, m)] = (time.monotonic(), datetime.now(UTC).isoformat(timespec="seconds"), df)
            frames.append(df)
            done.add((n, y, m))
            slug = re.sub(r"[^a-z0-9]+", "_", n.lower())
            try:  # the raw copy and its manifest entry; a failure here must not hide prices already read
                save_raw("S21", "kmv_live", f"{slug}_{y}-{m:02d}.html.gz", gzip.compress(body, mtime=0),
                         session.url, rows=len(df),
                         notes=f"KMV date-wise report {n} {y}-{m:02d} AllMarkets (live, D89)")  # fmt: skip
            except Exception as exc:  # noqa: BLE001
                log.warning("KMV raw page not saved: %s", str(exc)[:160])
    except Exception as exc:  # KmvError, httpx timeouts, a changed form: KMV is optional, data.gov.in stays
        error = f"{type(exc).__name__}: {str(exc)[:160]}"
        for key in need:
            if key in done:
                continue
            _FAILED[key[0]] = (time.monotonic(), error)  # only the pages that were not read pause
            if key in stale:
                frames.append(stale[key])  # the last read of this page, with its own dates
    finally:
        if session is not None:
            session.close()
    return frames, error


def rows(commodity: str, today: date | None = None) -> dict:
    """Latest KMV report per (market, variety, grade) for a data.gov.in commodity name, within the live
    lookback window: {"mapped", "rows", "fetched_at", "error"}. Rows look like the data.gov.in board's
    rows."""
    today = today or date.today()
    names = names_for(commodity)
    if not names:
        return {"mapped": False, "kmv_names": [], "rows": [], "fetched_at": None, "error": None}
    if os.environ.get("MAARU_KMV_LIVE", "1") == "0":  # tests: no network
        return {"mapped": True, "kmv_names": names, "rows": [], "fetched_at": None, "error": "disabled"}
    months = _months(today)
    if _all_cached(names, months, today):
        frames, error = _fetch(names, months, today)  # cache only: no network, no waiting
    else:
        with _LOCK:  # one KMV conversation at a time; re-checks the cache inside
            frames, error = _fetch(names, months, today)
    fetched = [v[1] for k, v in list(_PAGES.items()) if k[0] in names and k[1:] in set(months)]
    df = pd.concat([f for f in frames if not f.empty], ignore_index=True) if frames else pd.DataFrame()
    out = []
    if not df.empty:
        lookback = int(get_assumption("live_prices.lookback_days").value)
        df = df[df["unit"].astype(str).str.strip().str.lower().isin({"quintal", "quintals", "qtl"})]
        df = df.dropna(subset=["date", "modal_price"])
        df = df[(df["modal_price"] > 0) & (df["date"].dt.date <= today)]
        df = df[df["date"].dt.date >= today - timedelta(days=lookback)]
        df = df.sort_values(["date", "arrivals"], ascending=[False, False])
        latest = df.drop_duplicates(subset=["market", "variety", "grade"], keep="first")
        for r in latest.itertuples():
            out.append(
                {
                    "market": str(r.market),
                    "district": str(r.district),
                    "variety": str(r.variety),
                    "grade": str(r.grade),
                    "date": r.date.date().isoformat(),
                    "days_old": (today - r.date.date()).days,
                    "min_price": float(r.min_price),
                    "max_price": float(r.max_price),
                    "modal_price": float(r.modal_price),
                    "arrivals_q": None if pd.isna(r.arrivals) else float(r.arrivals),
                    "source": "S21",
                    "kmv_commodity": str(r.kmv_commodity),
                }
            )
    return {
        "mapped": True,
        "kmv_names": names,
        "rows": out,
        "fetched_at": max(fetched) if fetched else None,
        "error": error if not out else None,
    }


def warm(commodities: list[str], today: date | None = None) -> None:
    """Pre-read KMV for the main crops in the background refresh, so the farmer's screen does not wait."""
    for c in commodities:
        rows(c, today)
