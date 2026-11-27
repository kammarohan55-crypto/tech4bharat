"""S23 Minimum Support Prices from CACP (cacp.da.gov.in), crop years 2010-11 onwards.

The CACP MSP page renders a JSON file (`/json.json`) with season, commodity, `financialyear` and the fixed and
recommended prices. `financialyear` Y is crop year Y-(Y+1): Paddy Common 2024 -> ₹2,300 = KMS 2024-25.
'-' means not announced yet and stays missing.

Availability (point in time): the JSON carries no announcement dates. Until each year's PIB date is
sourced, `available_at` uses a conservative date per season from config/assumptions.yaml
(`msp.available_*`), chosen after the usual announcement month, so a forecast can never use an MSP
before it was public.
"""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urljoin

import pandas as pd

from maaru.config import get_assumption
from maaru.data.context import PROCESSED, ipv4_client, save_raw, sources
from maaru.data.crops import storage_crops

OUT = PROCESSED / "msp.parquet"


def fetch() -> Path:
    url = urljoin(sources()["cacp"]["msp_page"], "/json.json")
    with ipv4_client(min_interval=2.0) as c:
        body = c.get(url, use_cache=False).body
    return save_raw(
        "S23", "cacp", "msp.json", body, url, rows=len(json.loads(body)), notes="CACP MSP table JSON"
    )


def _available_at(season: str, year: int) -> pd.Timestamp:
    s = season.lower()
    if "kharif" in s:
        md = get_assumption("msp.available_kharif_month_day").value
        return pd.Timestamp(f"{year}-{md}")
    if "rabi" in s:
        md = get_assumption("msp.available_rabi_month_day").value
        return pd.Timestamp(f"{year}-{md}")
    # copra: the CACP row for crop year Y is the MSP for season Y+1, approved Nov(Y)-Feb(Y+1)
    # (see the assumptions note)
    md = get_assumption("msp.available_commercial_month_day").value
    return pd.Timestamp(f"{year + 1}-{md}")


def normalise(raw_json: Path) -> pd.DataFrame:
    rows = json.loads(raw_json.read_text(encoding="utf-8"))
    to_crop = {n: c["key"] for c in storage_crops() for n in c.get("cacp_msp_names", [])}
    out = []
    for r in rows:
        key = to_crop.get(r["commodityname"])
        if key is None:
            continue
        price = pd.to_numeric(str(r.get("fixed_price", "")).replace(",", ""), errors="coerce")
        y = int(r["financialyear"])
        out.append(
            {
                "crop": key,
                "cacp_name": r["commodityname"],
                "season": r["seasonname"],
                "crop_year": y,
                "crop_year_label": f"{y}-{str(y + 1)[-2:]}",
                "msp_inr_per_q": price,
                "available_at": _available_at(r["seasonname"], y),
                "source": "S23 CACP",
            }
        )
    df = pd.DataFrame(out).sort_values(["crop", "cacp_name", "crop_year"]).reset_index(drop=True)
    return df


def build(raw_json: Path | None = None) -> pd.DataFrame:
    df = normalise(raw_json or fetch())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT, index=False)
    return df
