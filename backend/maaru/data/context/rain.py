"""S6 rainfall: ERA5 daily precipitation via the Open-Meteo archive API, one point per Karnataka district.

District point = median latitude/longitude of that district's markets in the S1 arrivals data (geography
only). One request per district (1981 -> today), polite and cached raw in the manifest. Protocol §4:
`available_at` = date + 6 days (ERA5 reaches the archive with a lag of about 5 days). ERA5 is used end to end
(training and live) so the two never differ; IMD gridded data is only for validation.
"""

from __future__ import annotations

import json
from datetime import date, timedelta

import pandas as pd

from maaru.data.context import PROCESSED, ipv4_client, save_raw, sources

OUT = PROCESSED / "rain_district_daily.parquet"
AVAILABILITY_LAG_DAYS = 6
START = "1981-01-01"
# Same district, different spellings in the market data (Ramanagara was renamed Bengaluru South in 2024).
DISTRICT_ALIASES = {
    "Chamarajanagara": "Chamarajanagar",
    "Davangere": "Davanagere",
    "Bengaluru South": "Ramanagara",
}


def canonical_district(name: str) -> str:
    n = str(name).strip().title()
    return DISTRICT_ALIASES.get(n, n)


def district_points() -> pd.DataFrame:
    s1 = pd.read_parquet(PROCESSED / "arrivals_storage_s1.parquet", columns=["district", "lat", "lon"])
    s1 = s1.dropna()
    s1 = s1[(s1["lat"].between(11.5, 18.6)) & (s1["lon"].between(74.0, 78.6))]  # inside Karnataka's bbox
    pts = s1.groupby(s1["district"].map(canonical_district))[["lat", "lon"]].median().round(3)
    return pts.reset_index()


def fetch(end: date | None = None) -> list:
    end = end or date.today() - timedelta(days=AVAILABILITY_LAG_DAYS)
    url = sources()["open_meteo"]["archive_url"]
    paths = []
    from maaru.data.context import RAW_ROOT

    today_dir = RAW_ROOT / "open_meteo" / date.today().isoformat()
    # Open-Meteo weighs long requests as many calls (free tier: 600/min); 20 s apart stays well inside it.
    with ipv4_client(min_interval=20.0, timeout=300) as c:
        for _, r in district_points().iterrows():
            name = f"era5_{r['district'].lower().replace(' ', '_')}_{START}_{end.isoformat()}.json"
            if (today_dir / name).exists():  # resume: never re-request a district already saved
                paths.append(save_raw("S6", "open_meteo", name, (today_dir / name).read_bytes(), url))
                continue
            params = {
                "latitude": r["lat"],
                "longitude": r["lon"],
                "start_date": START,
                "end_date": end.isoformat(),
                "daily": "precipitation_sum",
                "timezone": "Asia/Kolkata",
            }
            body = c.get(url, params, use_cache=False).body
            paths.append(
                save_raw("S6", "open_meteo", name, body, url, notes=f"district={r['district']} {params}")
            )
    return paths


def normalise(paths: list) -> pd.DataFrame:
    parts = []
    for p in paths:
        d = json.loads(p.read_text(encoding="utf-8"))
        district = p.stem.split("_")[1:-2]
        df = pd.DataFrame(
            {"date": pd.to_datetime(d["daily"]["time"]), "rain_mm": d["daily"]["precipitation_sum"]}
        )
        df["district"] = " ".join(district).title()
        parts.append(df)
    out = pd.concat(parts, ignore_index=True)
    out["available_at"] = out["date"] + pd.Timedelta(days=AVAILABILITY_LAG_DAYS)
    out["source"] = "S6 Open-Meteo ERA5"
    return out


def build() -> pd.DataFrame:
    df = normalise(fetch())
    df.to_parquet(OUT, index=False)
    return df
