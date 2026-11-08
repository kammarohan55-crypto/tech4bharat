"""Village -> mandi road distances via OSRM `table` (S8), saved raw and cached (D46)."""

from __future__ import annotations

import json
import random
from datetime import UTC, date, datetime

import pandas as pd
import yaml

from maaru.config import REPO_ROOT, get_assumption, settings
from maaru.data.manifest import Manifest
from maaru.geo.mandis import OUT as MANDIS_YAML
from maaru.geo.osm import load_villages
from maaru.http import PoliteClient

INTERIM = REPO_ROOT / "data" / "interim"


def sample_villages(villages: list[dict]) -> list[dict]:
    """Deterministic sample (seed and size from assumptions.yaml)."""
    n = int(get_assumption("backtest_sampling.villages_per_crop").value)
    seed = int(get_assumption("backtest_sampling.village_seed").value)
    pool = sorted(villages, key=lambda v: v["village_id"])
    return sorted(random.Random(seed).sample(pool, min(n, len(pool))), key=lambda v: v["village_id"])


def osrm_table(villages: list[dict], mandis: list[dict], run: str | None = None) -> pd.DataFrame:
    base = (settings().osrm_base_url or "https://router.project-osrm.org").rstrip("/")
    pts = villages + mandis
    coords = ";".join(f"{p['lon']:.6f},{p['lat']:.6f}" for p in pts)
    src = ";".join(str(i) for i in range(len(villages)))
    dst = ";".join(str(i) for i in range(len(villages), len(pts)))
    url = f"{base}/table/v1/driving/{coords}"
    client = PoliteClient(min_interval=2.0, timeout=120)  # disk-cached: the demo server is for light use
    r = client.get(url, {"sources": src, "destinations": dst, "annotations": "distance,duration"})
    body = r.json()
    if body.get("code") != "Ok":
        raise RuntimeError(f"OSRM error: {body.get('code')} {body.get('message')}")
    raw_dir = REPO_ROOT / "data" / "raw" / "osrm" / (run or date.today().isoformat())
    raw_dir.mkdir(parents=True, exist_ok=True)
    from maaru.geo.osm import _save

    _save(raw_dir, "table_villages_mandis.json", r.body, base + "/table/v1/driving/<coords>", Manifest(),
          len(villages) * len(mandis), f"{len(villages)} villages x {len(mandis)} mandis")  # fmt: skip
    rows = []
    for i, v in enumerate(villages):
        for j, m in enumerate(mandis):
            d, t = body["distances"][i][j], body["durations"][i][j]
            rows.append(
                {
                    "village_id": v["village_id"],
                    "village": v["name"],
                    "mandi": m["market"],
                    "road_km": None if d is None else round(d / 1000, 2),
                    "duration_min": None if t is None else round(t / 60, 1),
                    "source": "OSRM demo server (S8)",
                    "fetched_at": r.fetched_at,
                }  # fmt: skip
            )
    return pd.DataFrame(rows)


def build(villages_raw, run: str | None = None) -> dict:
    villages = sample_villages(load_villages(villages_raw))
    mandis = [
        m for m in yaml.safe_load(MANDIS_YAML.read_text(encoding="utf-8"))["mandis"] if m["lat"] is not None
    ]
    df = osrm_table(villages, mandis, run)
    INTERIM.mkdir(parents=True, exist_ok=True)
    df.to_parquet(INTERIM / "distances.parquet", index=False)
    out = REPO_ROOT / "reports" / "geo"
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(villages).to_csv(out / "villages_sample.csv", index=False)
    write_map(villages, mandis, out / "mandis_map.svg")
    meta = {
        "built_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "villages": len(villages),
        "mandis": len(mandis),
        "pairs": len(df),
        "missing_routes": int(df["road_km"].isna().sum()),
        "status": "INTERIM: mandi points are OSM town points (human_checked false); replace with S1 lat/lon",
    }
    from maaru.data.manifest import sha256_file
    from maaru.data.pipeline import provenance_stamp

    meta["provenance"] = provenance_stamp([sha256_file(villages_raw), sha256_file(MANDIS_YAML)])
    (out / "distances_summary.json").write_text(json.dumps(meta, indent=2), "utf-8")
    return meta


def write_map(villages: list[dict], mandis: list[dict], path) -> None:
    """A plain SVG map (lon/lat) of sampled villages and mandis, for the human spot-check."""
    pts = villages + mandis
    lo_x, hi_x = min(p["lon"] for p in pts), max(p["lon"] for p in pts)
    lo_y, hi_y = min(p["lat"] for p in pts), max(p["lat"] for p in pts)
    W, H, pad = 900, 700, 40

    def xy(p):
        x = pad + (p["lon"] - lo_x) / (hi_x - lo_x) * (W - 2 * pad)
        return x, H - pad - (p["lat"] - lo_y) / (hi_y - lo_y) * (H - 2 * pad)

    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" font-family="sans-serif">',
             f'<rect width="{W}" height="{H}" fill="#fbf7ef"/>',
             '<text x="20" y="24" font-size="15" fill="#12372a">Sampled villages (green) and mandis (red), '
             'OSM points; interim until S1 coordinates and a human map check</text>']  # fmt: skip
    for v in villages:
        x, y = xy(v)
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="#2f8f62"/>')
    for m in mandis:
        x, y = xy(m)
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="6" fill="#e2553f"/>')
        parts.append(
            f'<text x="{x + 8:.1f}" y="{y + 4:.1f}" font-size="12" fill="#1d2a24">{m["market"]}</text>'
        )
    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf-8")
