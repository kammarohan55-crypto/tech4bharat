"""S20 Karnataka reservoirs, daily, from the National Water Data Portal (CKAN), 1990 onwards.

One open CSV (licence "Other (Open)") with level, gross and live storage, % full, inflow, outflow and canal
withdrawal per dam per day. We keep every column we can parse and normalise names. `available_at` =
date + `AVAILABILITY_LAG_DAYS` (7, F17 protocol §4): the portal refreshes the file about weekly, so a
reading is treated as known only a week later until the real publication lag is measured.
"""

from __future__ import annotations

import io
import re
from pathlib import Path

import pandas as pd

from maaru.data.context import PROCESSED, ipv4_client, save_raw, sources

OUT = PROCESSED / "reservoirs_ka.parquet"
AVAILABILITY_LAG_DAYS = 7  # F17 protocol §4 (design until measured)


def _resource_url(client) -> tuple[str, str]:
    cfg = sources()["nwdp"]
    meta = client.get(
        cfg["ckan_api"] + "package_show", {"id": cfg["reservoir_package"]}, use_cache=False
    ).json()
    res = [r for r in meta["result"]["resources"] if str(r.get("format", "")).upper() == "CSV"]
    if len(res) != 1:
        raise RuntimeError(f"expected one CSV resource in {cfg['reservoir_package']}, found {len(res)}")
    return res[0]["url"], res[0].get("last_modified") or ""


def fetch() -> Path:
    with ipv4_client(min_interval=2.0, timeout=300) as c:
        url, modified = _resource_url(c)
        body = c.get(url, use_cache=False).body
    return save_raw(
        "S20",
        "nwdp",
        "karnataka_man_reservoir_data.csv",
        body,
        url,
        rows=body.count(b"\n") - 1,
        notes=f"NWDP CKAN resource last_modified={modified}",
    )


def _snake(col: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", col.strip().lower()).strip("_")


def normalise(raw_csv: Path) -> pd.DataFrame:
    """Parse the NWDP CSV into tidy daily rows; unknown columns are kept (snake_case), nothing is invented."""
    df = pd.read_csv(io.BytesIO(raw_csv.read_bytes()), low_memory=False)
    df.columns = [_snake(c) for c in df.columns]
    date_col = next(c for c in df.columns if "date" in c)
    name_col = next(
        c for c in df.columns if c in ("reservoir_name", "reservoir", "dam_name", "station_name", "name")
    )
    df["date"] = pd.to_datetime(
        df[date_col], dayfirst=True, errors="coerce"
    ).dt.normalize()  # drop clock time
    df["reservoir"] = df[name_col].astype(str).str.strip().str.title()
    bad = df["date"].isna().sum()
    df = df.dropna(subset=["date"])
    for c in df.columns:
        if c not in ("date", "reservoir", date_col, name_col) and df[c].dtype == object:
            num = pd.to_numeric(df[c].astype(str).str.replace(",", ""), errors="coerce")
            if num.notna().mean() > 0.5:
                df[c] = num
    df["available_at"] = df["date"] + pd.Timedelta(days=AVAILABILITY_LAG_DAYS)
    df = df.drop(columns=[c for c in (date_col, name_col) if c not in ("date", "reservoir")])
    df = df.sort_values(["reservoir", "date"]).drop_duplicates(["reservoir", "date"], keep="last")
    df.attrs["unparsed_dates"] = int(bad)
    return df.reset_index(drop=True)


def build(raw_csv: Path | None = None) -> pd.DataFrame:
    raw_csv = raw_csv or fetch()
    df = normalise(raw_csv)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT, index=False)
    return df
