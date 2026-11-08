"""Live mandi price board (F12): today's and the latest real prices at every Karnataka mandi.

Sources (both official data.gov.in APIs, docs/DATA_SOURCES.md):
* S3  — today's snapshot. It fills in during the day, so today's rows are labelled "partial".
* S3b — daily history, one query per day for the last `live_prices.lookback_days` days.

Every query is fetched with the verified split method (D37/D42: sort by commodity, re-fetch any
commodity straddling a page boundary, check rows == API total and every row distinct). A refresh
records each query's verification and is only marked complete if all queries pass.

The board compares like with like (D42): the "highest vs lowest" summary uses ONE variety+grade, ONE
date, and at least two different mandis; ties are listed, and a partial (today, still reporting) date
is flagged. Every row says which date and source it comes from; nothing is estimated or filled in.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd

from maaru.config import REPO_ROOT, get_assumption, settings
from maaru.costs.units import inr_per_kg
from maaru.data.manifest import Manifest
from maaru.data.ogd import OgdError, fetch_split_complete
from maaru.http import PoliteClient

LIVE_DIR = REPO_ROOT / "data" / "interim" / "live"
INDEX = LIVE_DIR / "latest_refresh.json"

S3_FIELDS = {
    "arrival_date": "date",
    "district": "district",
    "market": "market",
    "commodity": "commodity",
    "variety": "variety",
    "grade": "grade",
    "min_price": "min_price",
    "max_price": "max_price",
    "modal_price": "modal_price",
}
S3B_FIELDS = {
    "Arrival_Date": "date",
    "District": "district",
    "Market": "market",
    "Commodity": "commodity",
    "Variety": "variety",
    "Grade": "grade",
    "Min_Price": "min_price",
    "Max_Price": "max_price",
    "Modal_Price": "modal_price",
}
SPLIT = {
    "S3": {"sort_key": "commodity.keyword", "filter_key": "commodity", "record_field": "commodity"},
    "S3b": {"sort_key": "Commodity", "filter_key": "Commodity", "record_field": "Commodity"},
}


class RefreshTooSoon(RuntimeError):
    pass


@dataclass
class Refresh:
    fetched_at: str
    pages: list[dict]  # {"path", "source", "exclude": [...], "record_field"}
    queries: list[dict] = field(default_factory=list)  # per-query verification

    @property
    def complete(self) -> bool:
        return bool(self.queries) and all(q["complete"] for q in self.queries)

    def to_json(self) -> dict:
        return {
            "fetched_at": self.fetched_at,
            "complete": self.complete,
            "queries": self.queries,
            "pages": self.pages,
        }


def last_refresh(index: Path = INDEX) -> Refresh | None:
    if not index.exists():
        return None
    d = json.loads(index.read_text(encoding="utf-8"))
    return Refresh(d["fetched_at"], d["pages"], d.get("queries", []))


def _rel(p: Path) -> str:
    p = Path(p).resolve()
    root = REPO_ROOT.resolve()
    return p.relative_to(root).as_posix() if p.is_relative_to(root) else str(p)


def _abs(rel: str) -> Path:
    p = Path(rel)
    return p if p.is_absolute() else REPO_ROOT / p


def refresh(
    *,
    state: str = "Karnataka",
    today: date | None = None,
    force: bool = False,
    client: PoliteClient | None = None,
    manifest: Manifest | None = None,
    raw_root: Path | None = None,
    index: Path = INDEX,
    log=print,
) -> Refresh:
    """Fetch S3 (today) + S3b (each of the last N days) completely; save raw; write the index."""
    prev = last_refresh(index)
    min_gap = timedelta(minutes=float(get_assumption("live_prices.min_refresh_minutes").value))
    if prev and not force:
        age = datetime.now(UTC) - datetime.fromisoformat(prev.fetched_at)
        if age < min_gap:
            raise RefreshTooSoon(
                f"last refresh was {int(age.total_seconds() // 60)} min ago (minimum gap {min_gap})"
            )

    s = settings()
    if not (s.data_gov_in_price_resource_id and s.data_gov_in_history_resource_id):
        raise OgdError("data.gov.in resource ids are not set in .env")
    today = today or date.today()
    now = datetime.now(UTC)
    own_client = client is None
    common = dict(
        run_label=f"live_{now:%Y-%m-%dT%H%M%SZ}",
        client=client or PoliteClient(min_interval=1.0, cache_dir=None),
        manifest=manifest or Manifest(),
        raw_root=raw_root,
        log=log,
    )
    jobs = [("S3", s.data_gov_in_price_resource_id, {"state.keyword": state}, "today")]
    for k in range(1, int(get_assumption("live_prices.lookback_days").value) + 1):
        d = today - timedelta(days=k)
        jobs.append(
            (
                "S3b",
                s.data_gov_in_history_resource_id,
                {"State": state, "Arrival_Date": f"{d:%d/%m/%Y}"},
                str(d),
            )
        )

    pages, queries = [], []
    try:
        for source, rid, filters, label in jobs:
            r = fetch_split_complete(
                source_id=source, resource_id=rid, filters=filters, **SPLIT[source], **common
            )
            for p in r.pages:
                pages.append(
                    {
                        "path": _rel(p["path"]),
                        "source": source,
                        "exclude": p["exclude"],
                        "record_field": r.record_field,
                    }
                )
            queries.append(
                {
                    "source": source,
                    "label": label,
                    "filters": filters,
                    "total": r.total,
                    "rows": r.rows,
                    "distinct": r.distinct,
                    "complete": r.complete,
                }
            )
            log(
                f"  {source} {label}: {r.rows:,} rows (API total {r.total:,}) "
                + ("ok" if r.complete else "INCOMPLETE")
            )
    finally:
        if own_client:
            common["client"].close()
    out = Refresh(now.isoformat(timespec="seconds"), pages, queries)
    index.parent.mkdir(parents=True, exist_ok=True)
    index.write_text(json.dumps(out.to_json(), indent=2), encoding="utf-8")
    return out


def load_refresh(ref: Refresh) -> tuple[pd.DataFrame, dict]:
    """All rows from one refresh in a common schema + counts of rows dropped as invalid."""
    frames = []
    for page in ref.pages:
        recs = json.loads(_abs(page["path"]).read_text(encoding="utf-8")).get("records", [])
        skip, fld = set(page.get("exclude", [])), page.get("record_field")
        recs = [r for r in recs if not fld or str(r.get(fld)) not in skip]
        if not recs:
            continue
        df = pd.DataFrame.from_records(recs)
        fields = S3_FIELDS if page["source"] == "S3" else S3B_FIELDS
        df = df[[c for c in fields if c in df.columns]].rename(columns=fields)
        df["source"] = page["source"]
        frames.append(df)
    if not frames:
        return pd.DataFrame(columns=[*S3_FIELDS.values(), "source"]), {"raw_rows": 0, "dropped": {}}
    df = pd.concat(frames, ignore_index=True)
    raw_rows = len(df)
    for c in ("district", "market", "commodity", "variety", "grade"):
        df[c] = df[c].astype("string").str.strip()
    df["date"] = pd.to_datetime(df["date"], format="%d/%m/%Y", errors="coerce")
    for c in ("min_price", "max_price", "modal_price"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    bad_date = df["date"].isna()
    bad_price = ~(df[["min_price", "max_price", "modal_price"]] > 0).all(axis=1) & ~bad_date
    bad_order = ~((df["min_price"] <= df["modal_price"]) & (df["modal_price"] <= df["max_price"])) & ~(
        bad_date | bad_price
    )
    dup = df.duplicated() & ~(bad_date | bad_price | bad_order)
    dropped = {
        "unparseable_date": int(bad_date.sum()),
        "non_positive_or_missing_price": int(bad_price.sum()),
        "min_modal_max_order": int(bad_order.sum()),
        "duplicate_rows": int(dup.sum()),
    }
    keep = ~(bad_date | bad_price | bad_order | dup)
    return df[keep].reset_index(drop=True), {"raw_rows": raw_rows, "dropped": dropped}


def commodities(df: pd.DataFrame) -> list[dict]:
    g = df.groupby("commodity").agg(markets=("market", "nunique"), latest=("date", "max")).reset_index()
    g = g.sort_values(["markets", "commodity"], ascending=[False, True])
    return [
        {"commodity": r.commodity, "markets": int(r.markets), "latest_date": r.latest.date().isoformat()}
        for r in g.itertuples()
    ]


def _summary(latest: pd.DataFrame, today: date) -> dict | None:
    """Highest vs lowest within ONE (variety, grade) on ONE date across >= 2 different mandis.

    Picks the most recent such date; among groups on that date, the one with the most mandis."""
    best = None
    for (variety, grade, d), g in latest.groupby(["variety", "grade", "date"], dropna=False):
        n = g["market"].nunique()
        if n >= 2 and (best is None or (d, n) > best[0]):
            best = ((d, n), variety, grade, d, g)
    if best is None:
        return None
    _, variety, grade, d, g = best
    hi_p, lo_p = float(g["modal_price"].max()), float(g["modal_price"].min())
    return {
        "compare_date": d.date().isoformat(),
        "partial_day": bool((g["source"] == "S3").any() and d.date() == today),
        "variety": None if pd.isna(variety) else str(variety),
        "grade": None if pd.isna(grade) else str(grade),
        "markets_compared": int(g["market"].nunique()),
        "markets_total": int(latest["market"].nunique()),
        "highest": {
            "modal_price": hi_p,
            "markets": sorted(g.loc[g["modal_price"] == hi_p, "market"].unique()),
        },
        "lowest": {
            "modal_price": lo_p,
            "markets": sorted(g.loc[g["modal_price"] == lo_p, "market"].unique()),
        },
        "spread_modal": hi_p - lo_p,
        "note": "Same variety, grade and date; modal ₹/quintal as reported, before transport, "
        "commission and losses, so not yet what a farmer would take home.",
    }


def board(df: pd.DataFrame, commodity: str, today: date | None = None, district: str | None = None) -> dict:
    """Latest real report per (market, variety, grade) for one commodity, newest source first."""
    today = today or date.today()
    sub = df[df["commodity"].str.lower() == commodity.lower()]
    if district:
        sub = sub[sub["district"].str.lower() == district.lower()]
    if sub.empty:
        return {"commodity": commodity, "rows": [], "summary": None}
    # Latest date per (market, variety, grade); if S3 and S3b both report that date, prefer S3 (fresher).
    sub = sub.assign(_rank=(sub["source"] == "S3").astype(int))
    sub = sub.sort_values(["date", "_rank"], ascending=[False, False])
    latest = sub.drop_duplicates(subset=["market", "variety", "grade"], keep="first")
    latest = latest.sort_values("modal_price", ascending=False)
    rows = []
    for r in latest.itertuples():
        age = (today - r.date.date()).days
        rows.append(
            {
                "market": r.market,
                "district": r.district,
                "variety": r.variety,
                "grade": r.grade,
                "date": r.date.date().isoformat(),
                "days_old": age,
                "partial_day": bool(r.source == "S3" and age == 0),
                "source": r.source,
                "min_price": float(r.min_price),
                "max_price": float(r.max_price),
                "modal_price": float(r.modal_price),
                "modal_per_kg": round(inr_per_kg(float(r.modal_price)), 2),
            }
        )
    return {"commodity": commodity, "rows": rows, "summary": _summary(latest, today)}
