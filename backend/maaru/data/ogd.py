"""data.gov.in (OGD platform) fetchers for S3 (live daily prices) and S3b (price history).

Verified 7 Nov 2026 (docs/DATA_SOURCES.md):
* S3  resource 9ef84268-…: today's snapshot; lowercase fields; filter `filters[state.keyword]`.
* S3b resource 35985678-…: history; Capitalised fields; filters `filters[State]`,
  `filters[Commodity]`, `filters[Arrival_Date]` (DD/MM/YYYY); `sort[Arrival_Date]=asc` works.
* `limit` max 1000; the public sample key is capped at 10 rows, so a real key is required.

**Paging pitfall (found 7 Nov 2026).** Plain `offset` paging over S3b is NOT reliable: across a full
download it served ~24k rows twice and silently skipped others (an 18-date sample: 44 rows missing,
while the per-date API had no duplicates). So history is fetched as:
  1. paging sorted by Arrival_Date (each date's rows become contiguous);
  2. every date that straddles a page boundary re-fetched with a date filter (one page per day);
  3. verification: assembled rows == API total, and a random sample of other dates must match
     date-filtered queries exactly. Only a run that passes is marked complete.

Every response is saved exactly as received and registered in the manifest (API key stripped).
"""

from __future__ import annotations

import json
import random
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path

from maaru.config import REPO_ROOT, settings
from maaru.data.manifest import Manifest
from maaru.http import PoliteClient

OGD_BASE = "https://api.data.gov.in/resource/"
PAGE_SIZE = 1000
RUNS_DIR = REPO_ROOT / "data" / "interim" / "runs"


class OgdError(RuntimeError):
    pass


@dataclass
class FetchReport:
    source_id: str
    query: dict[str, str]
    total_reported: int = 0
    rows_saved: int = 0
    pages: list[Path] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        return self.rows_saved == self.total_reported


def _key() -> str:
    secret = settings().data_gov_in_api_key
    if not secret or not secret.get_secret_value():
        raise OgdError("DATA_GOV_IN_API_KEY is not set in .env (see docs/DATA_SOURCES.md S3)")
    return secret.get_secret_value()


def _slug(text: str) -> str:
    return "".join(c.lower() if c.isalnum() else "_" for c in text).strip("_")


def _query_desc(url: str, params: dict) -> str:
    return url + "?" + "&".join(f"{k}={v}" for k, v in params.items() if k != "api-key")


def fetch_paged(
    *,
    source_id: str,
    resource_id: str,
    filters: dict[str, str],
    sort: dict[str, str] | None = None,
    stem: str | None = None,
    run_date: date | None = None,
    run_label: str | None = None,
    client: PoliteClient | None = None,
    manifest: Manifest | None = None,
    raw_root: Path | None = None,
    log: Callable[[str], None] = print,
    quiet: bool = False,
) -> FetchReport:
    """Page through one filtered (optionally sorted) query, saving every page raw.

    Resumable within the same run folder: pages already on disk are re-read (and registered if a
    previous run died before registering them) instead of being fetched again."""
    run_date = run_date or date.today()
    raw_root = raw_root or REPO_ROOT / "data" / "raw"
    out_dir = raw_root / source_id.lower() / (run_label or run_date.isoformat())
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = manifest or Manifest()
    own_client = client is None
    client = client or PoliteClient(min_interval=1.0, cache_dir=None)

    if stem is None:
        stem = "_".join(_slug(v) for v in filters.values()) or "all"
        if sort:
            stem += "_sorted_" + "_".join(_slug(k) for k in sort)
    report = FetchReport(source_id=source_id, query=dict(filters))
    params_base: dict = {"api-key": _key(), "format": "json", "limit": PAGE_SIZE}
    params_base.update({f"filters[{k}]": v for k, v in filters.items()})
    params_base.update({f"sort[{k}]": v for k, v in (sort or {}).items()})
    url = OGD_BASE + resource_id

    try:
        offset = 0
        while True:
            path = out_dir / f"{stem}_offset_{offset:07d}.json"
            params = {**params_base, "offset": offset}
            if path.exists():
                page = json.loads(path.read_text(encoding="utf-8"))
                manifest.add(
                    path,
                    source_id=source_id,
                    url_or_page=_query_desc(url, params),
                    downloaded_by="code",
                    rows=len(page.get("records", [])),
                    notes=f"registered on resume; filters={filters} sort={sort} offset={offset}",
                )
            else:
                fetched = client.get(url, params, use_cache=False)
                page = fetched.json()
                if page.get("status") != "ok":
                    raise OgdError(f"{source_id} {filters} offset {offset}: status={page.get('status')!r}")
                path.write_bytes(fetched.body)
                manifest.add(
                    path,
                    source_id=source_id,
                    url_or_page=fetched.url,
                    downloaded_by="code",
                    rows=len(page.get("records", [])),
                    notes=f"filters={filters} sort={sort} offset={offset} total_reported={page.get('total')}",
                )
            records = page.get("records", [])
            report.total_reported = int(page.get("total") or 0)
            report.rows_saved += len(records)
            report.pages.append(path)
            if not quiet and (offset == 0 or offset % (PAGE_SIZE * 20) == 0):
                log(f"  {source_id} {filters}: {report.rows_saved:,}/{report.total_reported:,} rows")
            if not records or report.rows_saved >= report.total_reported:
                break
            offset += PAGE_SIZE
    finally:
        if own_client:
            client.close()
    return report


def _records(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8")).get("records", [])


def _row_key(r: dict) -> str:
    return json.dumps({k: str(v) for k, v in r.items()}, sort_keys=True)


@dataclass
class HistoryRun:
    commodity: str
    summary: dict
    summary_path: Path

    @property
    def complete(self) -> bool:
        return bool(self.summary.get("complete"))


def fetch_history_complete(
    commodity: str,
    *,
    state: str = "Karnataka",
    run_label: str | None = None,
    spot_checks: int = 12,
    seed: int = 20261107,
    client: PoliteClient | None = None,
    manifest: Manifest | None = None,
    raw_root: Path | None = None,
    runs_dir: Path | None = None,
    resource_id: str | None = None,
    log: Callable[[str], None] = print,
) -> HistoryRun:
    """S3b history for one commodity, sorted + boundary re-fetch + verification (see module doc)."""
    rid = resource_id or settings().data_gov_in_history_resource_id
    if not rid:
        raise OgdError("DATA_GOV_IN_HISTORY_RESOURCE_ID is not set in .env")
    run_label = run_label or f"{date.today().isoformat()}_sorted"
    runs_dir = runs_dir or RUNS_DIR
    manifest = manifest or Manifest()
    own_client = client is None
    client = client or PoliteClient(min_interval=1.0, cache_dir=None)
    common = dict(
        source_id="S3b", resource_id=rid, run_label=run_label, client=client, manifest=manifest,
        raw_root=raw_root, log=log,
    )  # fmt: skip
    filters = {"State": state, "Commodity": commodity}
    try:
        # 1. sorted paging
        rep = fetch_paged(filters=filters, sort={"Arrival_Date": "asc"}, **common)
        pages = [_records(p) for p in rep.pages]

        # 2. dates that straddle a page boundary -> re-fetch by date
        boundary: list[str] = []
        for a, b in zip(pages, pages[1:], strict=False):
            if a and b and a[-1].get("Arrival_Date") == b[0].get("Arrival_Date"):
                boundary.append(str(a[-1]["Arrival_Date"]))
        boundary = sorted(set(boundary))
        stem = f"{_slug(state)}_{_slug(commodity)}"
        date_pages: dict[str, list[str]] = {}
        for d in boundary:
            r = fetch_paged(
                filters={**filters, "Arrival_Date": d}, stem=f"{stem}_date_{_slug(d)}", quiet=True, **common
            )
            date_pages[d] = [p.name for p in r.pages]
        log(
            f"  {commodity}: {len(rep.pages)} sorted pages, {len(boundary)} boundary dates re-fetched by date"
        )

        # assemble: sorted rows except boundary dates, plus the date-filtered rows for those dates
        out_dir = rep.pages[0].parent
        assembled = [r for pg in pages for r in pg if str(r.get("Arrival_Date")) not in set(boundary)]
        for names in date_pages.values():
            for n in names:
                assembled += _records(out_dir / n)
        by_date: dict[str, list[str]] = {}
        for r in assembled:
            by_date.setdefault(str(r.get("Arrival_Date")), []).append(_row_key(r))

        # 3. verification: random non-boundary dates must match date-filtered queries exactly
        candidates = sorted(d for d in by_date if d not in set(boundary))
        sample = random.Random(seed).sample(candidates, min(spot_checks, len(candidates)))
        checks = []
        for d in sample:
            r = fetch_paged(
                filters={**filters, "Arrival_Date": d}, stem=f"{stem}_check_{_slug(d)}", quiet=True, **common
            )
            api_rows = sorted(_row_key(x) for p in r.pages for x in _records(p))
            ours = sorted(by_date.get(d, []))
            checks.append(
                {"date": d, "api_rows": len(api_rows), "assembled_rows": len(ours), "match": api_rows == ours}
            )

        distinct = len({k for v in by_date.values() for k in v})
        # Counts alone can hide "one row served twice + one row skipped" (the D37 failure), so the
        # gate also requires every assembled row to be distinct.
        complete = (
            len(assembled) == rep.total_reported
            and distinct == len(assembled)
            and all(c["match"] for c in checks)
        )
        summary = {
            "source_id": "S3b",
            "state": state,
            "commodity": commodity,
            "method": "sorted paging (sort[Arrival_Date]=asc) + boundary-date re-fetch + spot checks",
            "run_label": run_label,
            "raw_dir": out_dir.relative_to(REPO_ROOT).as_posix()
            if out_dir.is_relative_to(REPO_ROOT)
            else str(out_dir),
            "sorted_pages": [p.name for p in rep.pages],
            "boundary_dates": boundary,
            "boundary_date_pages": date_pages,
            "total_reported": rep.total_reported,
            "assembled_rows": len(assembled),
            "assembled_distinct_rows": distinct,
            "spot_check_count": len(checks),
            "spot_check_seed": seed,
            "spot_checks": checks,
            "complete": complete,
            "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        path = runs_dir / "s3b" / run_label / f"run_summary_{_slug(commodity)}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        ok = sum(c["match"] for c in checks)
        log(
            f"  {commodity}: assembled {len(assembled):,} rows ({distinct:,} distinct) vs API total "
            f"{rep.total_reported:,}; spot checks {ok}/{len(checks)} match → "
            + ("COMPLETE" if complete else "NOT complete")
        )
        return HistoryRun(commodity, summary, path)
    finally:
        if own_client:
            client.close()


def fetch_history(commodities: list[str], state: str = "Karnataka", **kwargs) -> list[HistoryRun]:
    """S3b: verified full price history for each commodity in a state."""
    return [fetch_history_complete(c, state=state, **kwargs) for c in commodities]


def fetch_live(state: str = "Karnataka", **kwargs) -> FetchReport:
    """S3: today's snapshot for a state (all commodities). Run in the evening (D5).

    The snapshot fills during the day, so every pull gets its own timestamped folder and is kept.
    """
    rid = settings().data_gov_in_price_resource_id
    if not rid:
        raise OgdError("DATA_GOV_IN_PRICE_RESOURCE_ID is not set in .env")
    now = datetime.now()
    kwargs.setdefault("run_label", f"{now:%Y-%m-%d}/{now:%H%M%S}")
    return fetch_paged(source_id="S3", resource_id=rid, filters={"state.keyword": state}, **kwargs)


@dataclass
class SplitResult:
    """One query fetched completely: pages to load (with values to exclude) + verification."""

    filters: dict[str, str]
    record_field: str
    total: int
    rows: int
    distinct: int
    pages: list[dict]  # {"path": Path, "exclude": [values of record_field to skip]}

    @property
    def complete(self) -> bool:
        return self.rows == self.total and self.distinct == self.rows

    def records(self) -> list[dict]:
        out = []
        for pg in self.pages:
            skip = set(pg["exclude"])
            out += [r for r in _records(pg["path"]) if str(r.get(self.record_field)) not in skip]
        return out


def fetch_split_complete(
    *,
    source_id: str,
    resource_id: str,
    filters: dict[str, str],
    sort_key: str,
    filter_key: str,
    record_field: str,
    **common,
) -> SplitResult:
    """Fetch a query that may exceed one page WITHOUT the offset-paging pitfall (D37):
    sort by `sort_key`; if it spans pages, re-fetch every `record_field` value that straddles a
    page boundary with `filters[filter_key]=value` and use those rows instead. Verifies
    rows == API total and every row distinct."""
    common = {k: v for k, v in common.items() if k not in ("quiet",)}
    rep = fetch_paged(
        source_id=source_id,
        resource_id=resource_id,
        filters=filters,
        sort={sort_key: "asc"},
        quiet=True,
        **common,
    )
    pages = [_records(p) for p in rep.pages]
    boundary = sorted(
        {
            str(a[-1].get(record_field))
            for a, b in zip(pages, pages[1:], strict=False)
            if a and b and a[-1].get(record_field) == b[0].get(record_field)
        }
    )
    use = [{"path": p, "exclude": boundary} for p in rep.pages]
    for v in boundary:
        r = fetch_paged(
            source_id=source_id,
            resource_id=resource_id,
            filters={**filters, filter_key: v},
            stem="_".join(_slug(x) for x in filters.values()) + f"_split_{_slug(v)}",
            quiet=True,
            **common,
        )
        if r.total_reported > PAGE_SIZE:
            raise OgdError(f"{source_id} {filters} {filter_key}={v} still spans pages; split further")
        use += [{"path": p, "exclude": []} for p in r.pages]
    res = SplitResult(filters, record_field, rep.total_reported, 0, 0, use)
    recs = res.records()
    res.rows, res.distinct = len(recs), len({_row_key(r) for r in recs})
    return res
