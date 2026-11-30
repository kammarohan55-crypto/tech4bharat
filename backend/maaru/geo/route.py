"""Route and transport-cost view for one village -> mandi (F14, D57).

* Road route (geometry, km, minutes) from OSRM `route` (S8), disk-cached.
* Goods-transport cost per crate and per trip from the pooled band rates (2015-16, sourced_stale) at each
  declared multiplier — shown as a range and labelled; field quotes replace it later. No fake precision.
* Nearest government bus stand (OSM amenity=bus_station) for the farmer's own travel. Bus fares are not
  open data and buses don't carry crates, so no bus cost is shown.
"""

from __future__ import annotations

import json
import math
from datetime import date
from pathlib import Path

from maaru.config import REPO_ROOT, get_assumption, settings
from maaru.costs.net import transport_band
from maaru.costs.units import crates_per_quintal
from maaru.data.manifest import Manifest
from maaru.geo.osm import OVERPASS, _save, load_places
from maaru.http import PoliteClient

VILLAGES_RAW = REPO_ROOT / "data" / "raw" / "osm" / "2026-11-07" / "villages_overpass.json"


def haversine_km(a: dict, b: dict) -> float:
    r = math.radians
    d = (
        math.sin(r(b["lat"] - a["lat"]) / 2) ** 2
        + math.cos(r(a["lat"])) * math.cos(r(b["lat"])) * math.sin(r(b["lon"] - a["lon"]) / 2) ** 2
    )
    return 6371 * 2 * math.asin(math.sqrt(d))


def bus_stands(districts: list[str], run: str | None = None) -> list[dict]:
    """KSRTC/other bus stations in the districts (one Overpass query, saved raw, disk-cached)."""
    names = "|".join(f"^{d}$" for d in districts)
    q = (
        '[out:json][timeout:120];area["name"="Karnataka"]["admin_level"="4"]->.ka;'
        f'area["name"~"{names}"]["admin_level"="5"](area.ka)->.d;'
        'nwr["amenity"="bus_station"](area.d);out center;'
    )
    r = PoliteClient(min_interval=2.0, timeout=180).get(OVERPASS, {"data": q})
    raw = REPO_ROOT / "data" / "raw" / "osm" / (run or date.today().isoformat())
    _save(raw, "bus_stations_overpass.json", r.body, OVERPASS, Manifest(), len(r.json().get("elements", [])),
          f"overpass query: {q}")  # fmt: skip
    out = []
    for e in r.json().get("elements", []):
        lat, lon = (
            e.get("lat") or e.get("center", {}).get("lat"),
            e.get("lon") or e.get("center", {}).get("lon"),
        )
        if lat and lon:
            t = e.get("tags", {})
            out.append({"name": t.get("name") or t.get("name:en") or "Bus station", "name_kn": t.get("name:kn"),
                        "operator": t.get("operator"), "lat": lat, "lon": lon})  # fmt: skip
    return out


def village_by_id(vid: str) -> dict | None:
    return next((v for v in load_places(VILLAGES_RAW) if v["village_id"] == vid), None)


def osrm_route(a: dict, b: dict) -> dict:
    base = (settings().osrm_base_url or "").rstrip("/")
    url = f"{base}/route/v1/driving/{a['lon']:.6f},{a['lat']:.6f};{b['lon']:.6f},{b['lat']:.6f}"
    body = (
        PoliteClient(min_interval=1.0, timeout=60)
        .get(url, {"overview": "simplified", "geometries": "geojson"})
        .json()
    )
    if body.get("code") != "Ok":
        raise RuntimeError(f"OSRM: {body.get('code')}")
    rt = body["routes"][0]
    return {
        "geometry": rt["geometry"],
        "road_km": round(rt["distance"] / 1000, 1),
        "minutes": round(rt["duration"] / 60),
    }


def transport_estimate(road_km: float, crates: int, crop: str = "Tomato") -> dict:
    """Per-crate and per-trip goods-transport cost range: field quotes if this band has enough (D61), else the
    stale band rates x declared multipliers (labelled)."""
    from maaru.costs.net import field_transport

    band = transport_band(road_km)
    mults = get_assumption("transport.multiplier_sensitivity").value
    fq = field_transport(road_km, crop)
    lo, hi = (fq["low"], fq["high"]) if fq else (band["low"] * min(mults), band["high"] * max(mults))
    cpq = crates_per_quintal(crop)
    return {"band_km": band["max_km"], "per_crate_low": lo, "per_crate_high": hi,
            "per_trip_low": round(lo * crates), "per_trip_high": round(hi * crates),
            "per_quintal_low": round(lo * cpq[0], 1) if cpq else None, "per_quintal_high": round(hi * cpq[0], 1) if cpq else None,
            "current": bool(fq),
            "label": fq["label"] if fq else (f"estimate from {get_assumption('transport.per_crate_bands_inr').label} band rates × "
                     f"{min(mults):g}–{max(mults):g}; no current field quotes for this distance yet")}  # fmt: skip


def hire_estimate(road_km: float, crates: int | None = None) -> dict:
    """Mini-truck hire for this trip from published operator rate cards (D85): base fare + per-km rate x road km,
    one way, as a low-high range across the cards, with each card's source and date. Not an official tariff."""
    e = get_assumption("transport.mini_truck_hire_rate_cards")
    cards = e.value
    lo = min(c["base_fare"] + c["per_km_low"] * road_km for c in cards)
    hi = max(c["base_fare"] + c["per_km_high"] * road_km for c in cards)
    out = {"per_trip_low": round(lo), "per_trip_high": round(hi), "one_way": True,
           "per_km_low": min(c["per_km_low"] for c in cards), "per_km_high": max(c["per_km_high"] for c in cards),
           "base_low": min(c["base_fare"] for c in cards), "base_high": max(c["base_fare"] for c in cards),
           "sources": [{k: c[k] for k in ("operator", "url", "checked")} for c in cards]}  # fmt: skip
    if crates:
        out |= {"crates": crates, "per_crate_low": round(lo / crates, 1), "per_crate_high": round(hi / crates, 1)}
    return out


def route_view(village_id: str, mandi: str, crates: int, stands: list[dict]) -> dict:
    import yaml

    v = village_by_id(village_id)
    m = next((x for x in yaml.safe_load((REPO_ROOT / "config" / "mandis.yaml").read_text(encoding="utf-8"))["mandis"]
              if x["market"] == mandi), None)  # fmt: skip
    if not v or not m:
        raise KeyError("unknown village or mandi")
    rt = osrm_route(v, m)
    near = min(stands, key=lambda s: haversine_km(v, s)) if stands else None
    return {"village": {k: v[k] for k in ("village_id", "name", "name_kn", "lat", "lon")},
            "mandi": {"market": m["market"], "lat": m["lat"], "lon": m["lon"], "coord_source": m["coord_source"]},
            "route": rt, "hire": hire_estimate(rt["road_km"], crates),
            "nearest_bus_stand": ({**near, "straight_km": round(haversine_km(v, near), 1)} if near else None),
            "bus_fare": "not shown: KSRTC fares are not open data, and buses don't carry produce crates",
            "bus_stand_note": "from OpenStreetMap; its bus-station coverage is incomplete, so a closer stand may exist"}  # fmt: skip


def save_json(obj, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), "utf-8")
