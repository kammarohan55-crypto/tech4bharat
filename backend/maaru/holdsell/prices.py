"""Daily storable-crop prices from the verified S3b runs (protocol §2), written to their own file (D69)."""

from __future__ import annotations

import pandas as pd

from maaru.data.clean import clean_s3b
from maaru.data.crops import storage_crop_aliases, storage_crop_names
from maaru.data.manifest import Manifest
from maaru.data.pipeline import latest_complete_run, load_s3b_run
from maaru.holdsell import PRICES, REPORTS


def _clean_one(raw: pd.DataFrame):
    clean, issues, _ = clean_s3b(raw)
    return clean, issues


def build(log=print, skip: tuple[str, ...] = (), workers: int = 6) -> dict:
    """`skip`: spellings whose verified download has not finished yet (they are added on a later build).
    The existing cleaning code runs once per commodity spelling (its keys include the commodity, so the
    result is identical to one big call, only much faster)."""
    summaries = latest_complete_run(crops=tuple(n for n in storage_crop_names() if n not in skip))
    raw = load_s3b_run(summaries, Manifest())
    log(f"loaded {len(raw):,} raw rows from {len(summaries)} verified runs")
    # one call per commodity spelling: identical results (the cleaning keys include the commodity) and
    # linear time; a single call over all 1.6M rows was measured to be far slower (26 Nov 2026)
    done = []
    for name, g in raw.groupby(raw["commodity"].astype(str).str.strip(), sort=False):
        done.append(_clean_one(g))
        log(f"cleaned {name}: {len(done[-1][0]):,} rows")
    clean = pd.concat([d[0] for d in done], ignore_index=True)
    issues = pd.concat([d[1] for d in done], ignore_index=True)
    aliases = storage_crop_aliases()  # one YAML read, then a dict lookup per row
    clean["crop"] = clean["commodity"].astype(str).str.strip().str.lower().map(aliases)
    unmapped = int(clean["crop"].isna().sum())
    if unmapped:
        raise ValueError(f"{unmapped} rows have a commodity not in storage_crops.yaml")
    PRICES.parent.mkdir(parents=True, exist_ok=True)
    clean.to_parquet(PRICES, index=False)
    by_crop = (
        clean.groupby("crop")
        .agg(
            rows=("date", "size"), first=("date", "min"), last=("date", "max"), markets=("market", "nunique")
        )
        .reset_index()
    )
    (REPORTS / "data").mkdir(parents=True, exist_ok=True)
    by_crop.to_csv(REPORTS / "data" / "prices_by_crop.csv", index=False)
    return {"raw_rows": len(raw), "clean_rows": len(clean), "issues": len(issues), "crops": len(by_crop)}


def load() -> pd.DataFrame:
    return pd.read_parquet(PRICES)
