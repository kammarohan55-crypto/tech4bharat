"""P1 pipeline: raw S3b pages -> validated `prices_daily` parquet + validation and coverage reports.

Outputs (numbers are only ever written by code, from real files):
* data/processed/prices_daily_s3b.parquet   clean rows (source + source_file_sha256 on every row)
* data/processed/price_issues_s3b.parquet   every dropped/flagged row with a reason
* reports/data/validation_<date>.json       counts of every drop/flag, date ranges, provenance stamp
* reports/data/coverage_<date>.md|csv       per market x crop reporting coverage

Look-ahead rule (D32): the static "which mandis are reliable enough" filter is computed ONLY on
dates before `backtest_periods.test_start`. Whole-history coverage is reported too, but labelled
descriptive and never used to select mandis.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import date
from pathlib import Path

import pandas as pd

from maaru.config import ASSUMPTIONS_PATH, REPO_ROOT, get_assumption
from maaru.data.clean import PROCESSED, clean_s3b, load_s3b_pages
from maaru.data.crops import advisory_crop_names
from maaru.data.manifest import MANIFEST_PATH, Manifest, sha256_file
from maaru.data.ogd import RUNS_DIR, _slug

REPORTS = REPO_ROOT / "reports" / "data"


def latest_complete_run(runs_dir: Path | None = None, crops: tuple[str, ...] | None = None) -> list[Path]:
    """For EACH expected crop, the newest run summary that passed verification.

    Picking per crop means a later partial re-fetch (say, Tomato only) can't silently drop Onion;
    a crop with no verified-complete run is an error, never a quiet omission."""
    crops = crops or advisory_crop_names()
    base = (runs_dir or RUNS_DIR) / "s3b"
    picked: list[Path] = []
    missing: list[str] = []
    for crop in crops:
        slug = _slug(crop)
        found = None
        for run in sorted((p for p in base.glob("*") if p.is_dir()), reverse=True):
            s = run / f"run_summary_{slug}.json"
            if s.exists() and json.loads(s.read_text(encoding="utf-8")).get("complete"):
                found = s
                break
        if found is None:
            missing.append(crop)
        else:
            picked.append(found)
    if missing:
        raise FileNotFoundError(
            f"no verified-complete S3b run for {', '.join(missing)} under {base}; "
            "run `python -m maaru.cli data fetch-historical`"
        )
    return picked


def load_s3b_run(summaries: list[Path], manifest: Manifest) -> pd.DataFrame:
    """Sorted pages minus boundary dates, plus the date-filtered pages for those dates.
    (Spot-check pages are verification only and are not loaded.)"""
    frames = []
    for sp in summaries:
        s = json.loads(sp.read_text(encoding="utf-8"))
        raw_dir = REPO_ROOT / s["raw_dir"]
        boundary = set(s["boundary_dates"])
        sorted_df = load_s3b_pages([raw_dir / n for n in s["sorted_pages"]], manifest)
        frames.append(sorted_df[~sorted_df["date"].astype(str).isin(boundary)])
        date_files = [raw_dir / n for names in s["boundary_date_pages"].values() for n in names]
        if date_files:
            frames.append(load_s3b_pages(date_files, manifest))
    return pd.concat(frames, ignore_index=True)


def provenance_stamp(input_shas: list[str], run_summaries: list[Path] | None = None) -> dict:
    """What a report was computed from: code version, config and inputs."""
    try:
        commit = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
        dirty = bool(
            subprocess.run(  # code/config only; reports are outputs
                ["git", "-C", str(REPO_ROOT), "status", "--porcelain", "--", ".", ":!reports"],
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
        )
    except (OSError, subprocess.CalledProcessError):
        commit, dirty = None, None
    return {
        "git_commit": commit,
        "git_dirty": dirty,
        "assumptions_sha256": sha256_file(ASSUMPTIONS_PATH),
        "manifest_sha256": sha256_file(MANIFEST_PATH) if MANIFEST_PATH.exists() else None,
        "inputs_sha256": hashlib.sha256("".join(sorted(input_shas)).encode()).hexdigest(),
        "inputs_count": len(input_shas),
        "run_summaries_sha256": {
            p.relative_to(REPO_ROOT).as_posix() if p.is_relative_to(REPO_ROOT) else str(p): sha256_file(p)
            for p in (run_summaries or [])
        },
    }


def coverage(prices: pd.DataFrame, before: pd.Timestamp | None = None) -> pd.DataFrame:
    """Per (district, market, commodity): first/last date, trading days, reporting rate.

    Reporting rate = days this market reported ÷ days ANY market in the state reported this
    commodity, within this market's own first..last span. If `before` is given, only rows dated
    strictly before it are used (the look-ahead-safe version for selecting mandis).
    """
    if before is not None:
        prices = prices[prices["date"] < before]
    cols = ["district", "market", "commodity", "first_date", "last_date", "trading_days"]
    cols += ["state_trading_days_in_span", "reporting_rate", "rows", "varieties"]
    if prices.empty:
        return pd.DataFrame(columns=cols)
    state_days = prices.groupby("commodity")["date"].apply(lambda s: pd.Index(s.unique()).sort_values())
    rows = []
    for (district, market, commodity), g in prices.groupby(["district", "market", "commodity"]):
        days = g["date"].nunique()
        first, last = g["date"].min(), g["date"].max()
        sd = state_days[commodity]
        span_days = int(((sd >= first) & (sd <= last)).sum())
        rows.append(
            {
                "district": district,
                "market": market,
                "commodity": commodity,
                "first_date": first.date(),
                "last_date": last.date(),
                "trading_days": int(days),
                "state_trading_days_in_span": span_days,
                "reporting_rate": round(days / span_days, 4) if span_days else None,
                "rows": int(len(g)),
                "varieties": int(g["variety"].nunique()),
            }
        )
    return pd.DataFrame(rows, columns=cols).sort_values(
        ["commodity", "trading_days"], ascending=[True, False]
    )


def eligibility(
    prices: pd.DataFrame, test_start: pd.Timestamp, min_cov: float, min_days: int = 0
) -> pd.DataFrame:
    """Static mandi filter (DATA_SOURCES §3.7) using ONLY pre-test data, plus descriptive full-history
    coverage for the report. Mandis with no pre-test history are not eligible: we can't judge them
    without looking at the test period."""
    full = coverage(prices)
    pre = coverage(prices, before=test_start)[
        ["district", "market", "commodity", "trading_days", "reporting_rate"]
    ]
    pre = pre.rename(
        columns={"trading_days": "pre_test_trading_days", "reporting_rate": "pre_test_reporting_rate"}
    )
    out = full.rename(columns={"reporting_rate": "full_history_rate_descriptive"}).merge(
        pre, on=["district", "market", "commodity"], how="left"
    )
    out["pre_test_trading_days"] = out["pre_test_trading_days"].fillna(0).astype(int)  # a count: 0 days
    rate_ok = out["pre_test_reporting_rate"].ge(min_cov).fillna(False).astype(bool)
    days_ok = out["pre_test_trading_days"] >= min_days
    out["eligible"] = rate_ok & days_ok
    out["reason"] = "ok"
    out.loc[~rate_ok, "reason"] = f"pre-test rate < {min_cov:.0%}"
    out.loc[rate_ok & ~days_ok, "reason"] = f"< {min_days} pre-test trading days"
    out.loc[out["pre_test_trading_days"] == 0, "reason"] = "no pre-test history"
    return out


def _norm_market(name: str) -> str:
    """Loose key for SUGGESTING renames only (never for merging): case, punctuation, 'APMC' suffix,
    and the Bangalore/Bengaluru spelling."""
    s = str(name).lower().replace("bengaluru", "bangalore")
    s = "".join(c if c.isalnum() else " " for c in s)
    return " ".join(w for w in s.split() if w != "apmc")


def rename_candidates(prices: pd.DataFrame) -> pd.DataFrame:
    """Pairs of market names whose loose key matches but whose spelling differs, per commodity, with
    each name's date range, so a human can confirm 'same mandi, renamed' before any merge."""
    spans = (
        prices.groupby(["commodity", "market", "district"])["date"]
        .agg(first="min", last="max", days="nunique")
        .reset_index()
    )
    spans["key"] = spans["market"].map(_norm_market)
    rows = []
    for (commodity, _key), g in spans.groupby(["commodity", "key"]):
        if g["market"].nunique() < 2:
            continue
        g = g.sort_values("first")
        old = g.iloc[0]
        for _, new in g.iloc[1:].iterrows():
            rows.append(
                {
                    "commodity": commodity,
                    "old_market": old["market"],
                    "old_district": old["district"],
                    "old_first": old["first"].date(),
                    "old_last": old["last"].date(),
                    "new_market": new["market"],
                    "new_district": new["district"],
                    "new_first": new["first"].date(),
                    "new_last": new["last"].date(),
                    "suggested_by": "loose name key (case/punctuation/APMC/Bengaluru)",
                    "human_confirmed": "",
                }
            )
    return pd.DataFrame(rows)


def rename_sentence(renames: pd.DataFrame, stamp: str) -> str:
    """Describe the rename candidates using numbers computed from the table itself."""
    if renames.empty:
        return "- No market-name rename candidates found."
    first = pd.to_datetime(renames["new_first"])
    ex = renames.sort_values("new_first").iloc[0]
    return (
        f"- {len(renames)} old→new market-name candidates (new names first seen between "
        f"{first.min().date()} and {first.max().date()}, median {first.median().date()}; e.g. "
        f"'{ex['old_market']}' → '{ex['new_market']}') are listed in `market_rename_candidates_{stamp}.csv` "
        "**for human review**; nothing is merged automatically (D6)."
    )


def _md_table(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        lines.append("| " + " | ".join("" if pd.isna(v) else str(v) for v in r.tolist()) + " |")
    return "\n".join(lines)


def build_s3b(summaries: list[Path] | None = None, today: date | None = None, log=print) -> dict:
    summaries = summaries or latest_complete_run()
    today = today or date.today()
    manifest = Manifest()
    raw = load_s3b_run(summaries, manifest)
    fetch_summaries = [json.loads(s.read_text(encoding="utf-8")) for s in summaries]
    rel_run = ", ".join(sorted({s.parent.relative_to(REPO_ROOT).as_posix() for s in summaries}))
    pages = sum(
        len(s["sorted_pages"]) + sum(len(v) for v in s["boundary_date_pages"].values())
        for s in fetch_summaries
    )
    log(f"loaded {len(raw):,} raw rows from {pages} pages of verified run {rel_run}")
    clean, issues, rep = clean_s3b(raw)

    PROCESSED.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)
    clean.to_parquet(PROCESSED / "prices_daily_s3b.parquet", index=False)
    issues.astype({c: "string" for c in issues.columns if issues[c].dtype == object}).to_parquet(
        PROCESSED / "price_issues_s3b.parquet", index=False
    )

    min_cov = float(get_assumption("data_quality.min_trading_day_coverage").value)
    test_start = pd.Timestamp(get_assumption("backtest_periods.test_start").value)
    min_days = int(get_assumption("data_quality.min_pre_test_trading_days").value)
    cov = eligibility(clean, test_start, min_cov, min_days)
    renames = rename_candidates(clean)
    renames.to_csv(REPORTS / f"market_rename_candidates_{today.isoformat()}.csv", index=False)
    stamp = today.isoformat()
    cov.to_csv(REPORTS / f"coverage_{stamp}.csv", index=False)

    validation = {
        "source": "S3b",
        "run_dir": rel_run,
        "pages": pages,
        "fetch_verification": [
            {
                k: s[k]
                for k in (
                    "commodity",
                    "method",
                    "total_reported",
                    "assembled_rows",
                    "assembled_distinct_rows",
                )
            }
            | {
                "boundary_dates_refetched": len(s["boundary_dates"]),
                "spot_checks_matched": f"{sum(c['match'] for c in s['spot_checks'])}/{len(s['spot_checks'])}",
            }
            for s in fetch_summaries
        ],
        **rep.to_dict(),
        "price_unit": "INR/quintal",
        "min_trading_day_coverage": min_cov,
        "min_pre_test_trading_days": min_days,
        "market_rename_candidates_for_review": int(len(renames)),
        "eligibility_window": f"dates before {test_start.date()} only (D32)",
        "market_crop_pairs": int(len(cov)),
        "eligible_pairs": int(cov["eligible"].sum()),
        "provenance": provenance_stamp(sorted(clean["source_file_sha256"].unique().tolist()), summaries),
    }
    validation["status"] = (
        "DRAFT: built from uncommitted code; commit, then rerun `data build` before citing"
        if validation["provenance"]["git_dirty"]
        else "citable"
    )
    (REPORTS / f"validation_{stamp}.json").write_text(json.dumps(validation, indent=2, default=str), "utf-8")

    prov = validation["provenance"]
    md = [
        f"# S3b price data: validation and coverage ({stamp})"
        + (
            " — DRAFT (built from uncommitted code; commit, then rerun `data build` before citing)"
            if prov["git_dirty"]
            else ""
        ),
        "",
        f"Source: data.gov.in variety-wise daily prices (S3b), verified run `{rel_run}` ({pages} pages, "
        "each sha256-registered in data/manifest.json). Generated by `python -m maaru.cli data build`. "
        "Prices are ₹/quintal. Arrivals are not in S3b; they come from S1 (pending).",
        "",
        f"Provenance: git `{prov['git_commit']}` (dirty: {prov['git_dirty']}), assumptions sha256 "
        f"`{prov['assumptions_sha256'][:12]}…`, manifest sha256 `{(prov['manifest_sha256'] or '')[:12]}…`, "
        f"inputs sha256 `{prov['inputs_sha256'][:12]}…` ({prov['inputs_count']} files).",
        "",
        "## Fetch verification",
        "",
        *[
            f"- {v['commodity']}: {v['assembled_rows']:,} rows assembled "
            f"vs API total {v['total_reported']:,}; "
            f"{v['boundary_dates_refetched']} page-boundary dates re-fetched by date; spot checks matched "
            f"{v['spot_checks_matched']} ({v['method']})"
            for v in validation["fetch_verification"]
        ],
        "",
        "## Validation counts (nothing silently fixed)",
        "",
        f"- Raw rows: {rep.raw_rows:,}; clean rows: {rep.clean_rows:,}; "
        f"date range {rep.date_min} → {rep.date_max}",
    ]
    md += [f"- {k}: {v:,}" for k, v in rep.counts.items()]
    md += ["", "## By commodity", ""]
    md += [
        f"- {c}: {d['rows']:,} rows, {d['markets']} markets, {d['date_min']} → {d['date_max']}"
        for c, d in rep.by_commodity.items()
    ]
    md += [
        "",
        "## Coverage per market × crop",
        "",
        f"- **eligible** uses only data before {test_start.date()} (the backtest's test start), so the "
        f"mandi list never depends on the test period (D32). "
        f"Thresholds: pre-test reporting rate ≥ {min_cov:.0%} and ≥ {min_days} pre-test trading days.",
        rename_sentence(renames, stamp),
        "- `full_history_rate_descriptive` uses all dates and is **descriptive only**; it is never used to "
        "select mandis.",
        "- Reporting rate = days the market reported ÷ days any Karnataka market reported that crop, within "
        "the market's own first–last span.",
        "",
    ]
    show = ["district", "market", "first_date", "last_date", "trading_days", "full_history_rate_descriptive"]
    show += ["pre_test_trading_days", "pre_test_reporting_rate", "eligible", "reason"]
    for com, g in cov.groupby("commodity"):
        md += [f"### {com} ({int(g['eligible'].sum())} eligible of {len(g)})", "", _md_table(g[show]), ""]
    (REPORTS / f"coverage_{stamp}.md").write_text("\n".join(md), "utf-8")
    log(f"wrote data/processed/prices_daily_s3b.parquet and reports/data/*_{stamp}.*")
    return validation
