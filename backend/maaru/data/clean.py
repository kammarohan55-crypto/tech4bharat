"""Clean raw S3b pages into `prices_daily` rows, applying docs/DATA_SOURCES.md §3.

Nothing is silently fixed:
* unparseable dates/prices, min>modal>max violations, duplicates and outliers are **counted and
  reported**; rows that can't be used are written to an issues table with a reason;
* outliers are **flagged, never removed or overwritten**;
* the outlier baseline is a *trailing* window (previous observations only), so a flag on day D
  never depends on prices after D.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from maaru.config import REPO_ROOT, get_assumption
from maaru.data.manifest import Manifest

PROCESSED = REPO_ROOT / "data" / "processed"
KEY_COLS = ["date", "market", "commodity", "variety", "grade"]
S3B_RENAME = {
    "Arrival_Date": "date",
    "State": "state",
    "District": "district",
    "Market": "market",
    "Commodity": "commodity",
    "Commodity_Code": "commodity_code",
    "Variety": "variety",
    "Grade": "grade",
    "Min_Price": "min_price",
    "Max_Price": "max_price",
    "Modal_Price": "modal_price",
}


@dataclass
class CleanReport:
    raw_rows: int = 0
    counts: dict[str, int] = field(default_factory=dict)
    clean_rows: int = 0
    date_min: str | None = None
    date_max: str | None = None
    by_commodity: dict[str, dict] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def load_s3b_pages(pages: list[Path], manifest: Manifest | None = None) -> pd.DataFrame:
    """Concatenate raw pages, tagging each row with the page's sha256 from the manifest."""
    manifest = manifest or Manifest()
    sha_by_path = {f["path"]: f["sha256"] for f in manifest.files()}
    frames = []
    for page in pages:
        rel = page.resolve().relative_to(manifest.root.resolve()).as_posix()
        if rel not in sha_by_path:
            raise RuntimeError(f"{rel} is not in the manifest; register raw files before cleaning")
        records = json.loads(page.read_text(encoding="utf-8")).get("records", [])
        if records:
            df = pd.DataFrame.from_records(records)
            df["source_file_sha256"] = sha_by_path[rel]
            frames.append(df)
    if not frames:
        return pd.DataFrame(columns=[*S3B_RENAME.values(), "source_file_sha256"])
    return pd.concat(frames, ignore_index=True).rename(columns=S3B_RENAME)


def flag_outliers(df: pd.DataFrame, window: int, threshold: float, min_periods: int) -> pd.Series:
    """True where modal deviates > threshold rolling MADs from the trailing median of the same
    (market, commodity, variety, grade) series. Uses only *previous* observations (closed='left')."""
    df = df.sort_values("date")
    keys = ["market", "commodity", "variety", "grade"]

    def per_series(s: pd.Series) -> pd.Series:
        s = s.astype(float)
        idx = s.index
        ts = pd.Series(s.to_numpy(), index=df.loc[idx, "date"].to_numpy())
        roll = ts.rolling(f"{window}D", closed="left", min_periods=min_periods)
        med = roll.median()
        mad = roll.apply(lambda w: np.median(np.abs(w - np.median(w))), raw=True)
        dev = (ts - med).abs()
        flag = (mad > 0) & (dev > threshold * mad)
        return pd.Series(flag.to_numpy(), index=idx)

    return df.groupby(keys, group_keys=False, dropna=False)["modal_price"].apply(per_series).reindex(df.index)


def clean_s3b(raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, CleanReport]:
    """Return (clean rows, issues rows with a reason, report)."""
    rep = CleanReport(raw_rows=len(raw))
    df = raw.copy()
    # The API returns some fields as text in older years and as numbers in newer ones
    # (e.g. Commodity_Code "24" vs 78); identifiers are normalised to text.
    for col in ("state", "district", "market", "commodity", "commodity_code", "variety", "grade"):
        df[col] = df[col].astype("string").str.strip()
    df["date"] = pd.to_datetime(df["date"], format="%d/%m/%Y", errors="coerce")
    for col in ("min_price", "max_price", "modal_price"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["source"] = "S3b"
    df["price_unit"] = "INR/quintal"

    issues = []

    def take(mask: pd.Series, reason: str) -> None:
        nonlocal df
        n = int(mask.sum())
        rep.counts[reason] = n
        if n:
            bad = df[mask].copy()
            bad["issue"] = reason
            issues.append(bad)
            df = df[~mask]

    take(df["date"].isna(), "unparseable_date")
    take(df[["min_price", "max_price", "modal_price"]].isna().any(axis=1), "unparseable_price")
    take((df[["min_price", "max_price", "modal_price"]] <= 0).any(axis=1), "non_positive_price")
    take(
        ~((df["min_price"] <= df["modal_price"]) & (df["modal_price"] <= df["max_price"])),
        "min_modal_max_order",
    )

    # Duplicates on the key: exact copies are dropped (counted); disagreeing ones keep the first row
    # in API order (documented rule) and every disagreeing row goes to the issues table.
    exact = df.duplicated(subset=[*KEY_COLS, "min_price", "max_price", "modal_price"], keep="first")
    take(exact, "exact_duplicate")
    dup_any = df.duplicated(subset=KEY_COLS, keep=False)
    if dup_any.any():
        disagree = df[dup_any].copy()
        disagree["issue"] = "disagreeing_duplicate_kept_first"
        issues.append(disagree)
    rep.counts["disagreeing_duplicate_groups"] = (
        int(df[dup_any].groupby(KEY_COLS, dropna=False).ngroups) if dup_any.any() else 0
    )
    df = df[~df.duplicated(subset=KEY_COLS, keep="first")]

    window = int(get_assumption("data_quality.outlier_window_days").value)
    threshold = float(get_assumption("data_quality.outlier_mad_threshold").value)
    min_periods = int(get_assumption("data_quality.outlier_min_periods").value)
    df = df.sort_values(["commodity", "market", "date"]).reset_index(drop=True)
    df["outlier_flag"] = flag_outliers(df, window, threshold, min_periods).fillna(False).astype(bool)
    rep.counts["outlier_flagged_kept"] = int(df["outlier_flag"].sum())

    rep.clean_rows = len(df)
    if len(df):
        rep.date_min, rep.date_max = str(df["date"].min().date()), str(df["date"].max().date())
    for com, g in df.groupby("commodity"):
        rep.by_commodity[str(com)] = {
            "rows": int(len(g)),
            "markets": int(g["market"].nunique()),
            "date_min": str(g["date"].min().date()),
            "date_max": str(g["date"].max().date()),
        }
    issues_df = (
        pd.concat(issues, ignore_index=True) if issues else pd.DataFrame(columns=[*df.columns, "issue"])
    )
    return df, issues_df, rep
