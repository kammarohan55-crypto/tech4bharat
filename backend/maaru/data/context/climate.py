"""S24 ENSO (NOAA CPC Oceanic Nino Index) and S25 Indian Ocean Dipole (NOAA PSL DMI, HadISST), monthly.

Long-lead monsoon signals for horizons beyond 3 months. Availability (point in time): ONI for a 3-month season
(e.g. ASO 2026) is posted early in the following month -> `available_at` = 10th of the month after the
season ends.
The PSL DMI series lags by about a month -> `available_at` = 15th of the second month after the month (both
conservative, status `design` in the module docstring; tighten if a release calendar is sourced).
"""

from __future__ import annotations

import io
from pathlib import Path

import pandas as pd

from maaru.data.context import PROCESSED, ipv4_client, save_raw, sources

OUT = PROCESSED / "climate_indices.parquet"
SEASON_END_MONTH = {
    "DJF": 2,
    "JFM": 3,
    "FMA": 4,
    "MAM": 5,
    "AMJ": 6,
    "MJJ": 7,
    "JJA": 8,
    "JAS": 9,
    "ASO": 10,
    "SON": 11,
    "OND": 12,
    "NDJ": 1,
}


def fetch() -> tuple[Path, Path]:
    cfg = sources()["noaa"]
    with ipv4_client(min_interval=2.0) as c:
        oni = c.get(cfg["oni_url"], use_cache=False).body
        dmi = c.get(cfg["dmi_url"], use_cache=False).body
    return (
        save_raw("S24", "noaa", "oni.ascii.txt", oni, cfg["oni_url"], notes="NOAA CPC ONI"),
        save_raw("S25", "noaa", "dmi.had.long.data", dmi, cfg["dmi_url"], notes="NOAA PSL DMI (HadISST)"),
    )


def parse_oni(path: Path) -> pd.DataFrame:
    df = pd.read_csv(io.StringIO(path.read_text(encoding="utf-8")), sep=r"\s+")
    df.columns = [c.upper() for c in df.columns]
    rows = []
    for _, r in df.iterrows():
        end_m = SEASON_END_MONTH[r["SEAS"]]
        end_y = int(r["YR"]) + (1 if r["SEAS"] == "NDJ" else 0)
        ref = pd.Timestamp(year=end_y, month=end_m, day=1)
        rows.append(
            {
                "series": "oni",
                "reference_month": ref,
                "value": float(r["ANOM"]),
                # protocol §4: season END (last day of the end month) + 1 month + 9 days
                "available_at": ref + pd.offsets.MonthEnd(0) + pd.DateOffset(months=1) + pd.Timedelta(days=9),
                "source": "S24 NOAA CPC",
            }
        )
    return pd.DataFrame(rows)


def parse_dmi(path: Path) -> pd.DataFrame:
    lines = path.read_text(encoding="utf-8").splitlines()
    first, last = (int(x) for x in lines[0].split()[:2])
    rows = []
    for ln in lines[1:]:
        parts = ln.split()
        if len(parts) != 13 or not parts[0].isdigit() or not first <= int(parts[0]) <= last:
            continue
        y = int(parts[0])
        for m, v in enumerate(parts[1:], start=1):
            val = float(v)
            if val <= -99:  # PSL missing-value marker
                continue
            ref = pd.Timestamp(year=y, month=m, day=1)
            rows.append(
                {
                    "series": "dmi",
                    "reference_month": ref,
                    "value": val,
                    "available_at": ref + pd.DateOffset(months=2) + pd.Timedelta(days=14),
                    "source": "S25 NOAA PSL",
                }
            )
    return pd.DataFrame(rows)


def build() -> pd.DataFrame:
    oni_p, dmi_p = fetch()
    df = pd.concat([parse_oni(oni_p), parse_dmi(dmi_p)], ignore_index=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT, index=False)
    return df
