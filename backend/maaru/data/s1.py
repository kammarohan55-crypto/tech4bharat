"""S1 (India Data Portal) extraction: stream the two zips, keep Karnataka rows for the advisory crops.

The zips stay untouched in data/raw/manual/idp/<date>/ (manifest-registered). Output:
data/processed/arrivals_s1.parquet with arrivals in tonnes (maaru.costs.units.to_tonnes; unknown units
-> null + counted), prices ₹/quintal as given, market codes and coordinates, source + source sha256.
"""

from __future__ import annotations

import json
import zipfile
from collections.abc import Iterable
from pathlib import Path

import pandas as pd

from maaru.config import REPO_ROOT
from maaru.costs.units import to_tonnes
from maaru.data.crops import advisory_crop_names
from maaru.data.manifest import Manifest

OUT = REPO_ROOT / "data" / "processed" / "arrivals_s1.parquet"
SCHEMAS = {
    "old": {"date": "report_date", "district": "district_name", "market": "market_center", "market_code": "market_code",
            "lat": "latitude", "lon": "longitude", "commodity": "commodity", "variety": "variety", "qty": "arrivals_tonnes",
            "qty_unit": "arrivals_unit", "min_price": "min_price", "max_price": "max_price", "modal_price": "modal_price"},
    "new": {"date": "date", "district": "district_name", "market": "market_center_name", "market_code": "market_center_code",
            "lat": "latitude", "lon": "longitude", "commodity": "commodity_name", "variety": "variety", "grade": "grade",
            "qty": "arrival_quantity", "qty_unit": "arrival_units", "min_price": "min_price", "max_price": "max_price",
            "modal_price": "modal_price"},
}  # fmt: skip


def extract(
    zip_path: Path,
    schema: str,
    state: str = "Karnataka",
    chunksize: int = 500_000,
    crops: Iterable[str] | None = None,
) -> tuple[pd.DataFrame, dict]:
    """Karnataka rows for `crops` (exact data.gov.in spellings, case-insensitive; default: advisory crops)."""
    cols = SCHEMAS[schema]
    crops = {c.lower() for c in (crops or advisory_crop_names())}
    sha = {f["path"]: f["sha256"] for f in Manifest().files()}[
        zip_path.resolve().relative_to(REPO_ROOT.resolve()).as_posix()
    ]
    frames, scanned = [], 0
    with zipfile.ZipFile(zip_path) as zf:
        name = next(i.filename for i in zf.infolist() if i.filename.lower().endswith(".csv"))
        with zf.open(name) as fh:
            for chunk in pd.read_csv(
                fh, usecols=["state_name", *cols.values()], dtype=str, chunksize=chunksize
            ):
                scanned += len(chunk)
                keep = (chunk["state_name"].str.strip().str.lower() == state.lower()) & (
                    chunk[cols["commodity"]].str.strip().str.lower().isin(crops)
                )
                if keep.any():
                    frames.append(chunk[keep])
    df = (
        pd.concat(frames, ignore_index=True)
        .rename(columns={v: k for k, v in cols.items()})
        .drop(columns="state_name")
    )
    if "grade" not in df:
        df["grade"] = pd.NA
    for c in ("qty", "min_price", "max_price", "modal_price", "lat", "lon"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["commodity"] = df["commodity"].str.strip().str.title()
    df["arrivals_tonnes"] = [
        to_tonnes(q, u) if pd.notna(q) else None for q, u in zip(df["qty"], df["qty_unit"], strict=True)
    ]
    df["source"], df["source_file_sha256"], df["s1_file"] = "S1", sha, schema
    stats = {"file": zip_path.name, "csv": name, "rows_scanned": scanned, "rows_kept": len(df),
             "unknown_arrival_units": int(df["arrivals_tonnes"].isna().sum() - df["qty"].isna().sum()),
             "arrival_units_seen": df["qty_unit"].value_counts().head(8).to_dict(),
             "date_min": str(df["date"].min().date()), "date_max": str(df["date"].max().date())}  # fmt: skip
    return df, stats


def build(
    raw_dir: Path,
    crops: Iterable[str] | None = None,
    out_path: Path = OUT,
    report_path: Path = REPO_ROOT / "reports" / "data" / "s1_extract.json",
) -> dict:
    """Default call = the advisory-crop extract used by the tomato pipeline (unchanged). F17 passes the storable
    crop spellings and its own output paths (D69) so the two pipelines never share files."""
    parts, stats = [], []
    for schema, pat in (("old", "*Old_Data*.zip"), ("new", "*New_Source*.zip")):
        z = next(raw_dir.glob(pat))
        df, st = extract(z, schema, crops=crops)
        parts.append(df)
        stats.append(st)
    out = pd.concat(parts, ignore_index=True)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out.drop(columns=["qty"]).astype(
        {"qty_unit": "string", "variety": "string", "grade": "string"}
    ).to_parquet(out_path, index=False)
    rep = {"files": stats, "rows": len(out), "by_commodity": out.groupby("commodity").size().to_dict(),
           "markets": int(out["market"].nunique())}  # fmt: skip
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(rep, indent=2, default=str), "utf-8")
    return rep
