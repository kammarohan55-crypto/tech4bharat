"""OpenStreetMap sources (S7): villages via one Overpass query, mandi towns via Nominatim.

Every response is saved raw under data/raw/osm/<run>/ and registered in the manifest. Nominatim is used
at most 1 request/second with a generic User-Agent (its usage policy), and results are cached on disk.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import yaml as _yaml

from maaru.config import REPO_ROOT
from maaru.data.manifest import Manifest
from maaru.http import PoliteClient

_SRC = _yaml.safe_load((REPO_ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))["osm"]
OVERPASS = _SRC["overpass_url"]
NOMINATIM = _SRC["nominatim_url"]


def nominatim_client() -> PoliteClient:
    """One shared client so the 1 request/second limit holds across a whole loop of queries."""
    return PoliteClient(min_interval=float(_SRC["nominatim_min_interval_s"]))


def _save(
    raw_dir: Path, name: str, body: bytes, url: str, manifest: Manifest, rows: int | None, notes: str
) -> Path:
    import hashlib

    raw_dir.mkdir(parents=True, exist_ok=True)
    p = raw_dir / name
    if p.exists() and hashlib.sha256(p.read_bytes()).hexdigest() != hashlib.sha256(body).hexdigest():
        # A new response differs from the saved one: keep both; never silently use unsaved data.
        n = 2
        while (raw_dir / f"{p.stem}_v{n}{p.suffix}").exists():
            n += 1
        p = raw_dir / f"{p.stem}_v{n}{p.suffix}"
    if not p.exists():
        p.write_bytes(body)
    manifest.add(p, source_id="S7", url_or_page=url, downloaded_by="code", rows=rows, notes=notes)
    return p


def fetch_villages(
    districts: list[str], run: str | None = None, client: PoliteClient | None = None, place: str = "village"
) -> Path:
    """All place=<place> nodes inside the named Karnataka districts (admin_level 5), one Overpass query.

    place="village" feeds the backtest sample; place="town|city" adds towns for the place lookup only."""
    names = "|".join(f"^{d}$" for d in districts)
    q = (
        '[out:json][timeout:180];area["name"="Karnataka"]["admin_level"="4"]->.ka;'
        f'area["name"~"{names}"]["admin_level"="5"](area.ka)->.d;'
        f'node["place"~"^({place})$"](area.d);out body;'
    )
    client = client or PoliteClient(min_interval=2.0, timeout=240)  # disk-cached: a rerun won't re-query
    r = client.get(OVERPASS, {"data": q})
    n = len(r.json().get("elements", []))
    raw = REPO_ROOT / "data" / "raw" / "osm" / (run or date.today().isoformat())
    fname = "villages_overpass.json" if place == "village" else "towns_overpass.json"
    return _save(raw, fname, r.body, OVERPASS, Manifest(), n, f"overpass query: {q}")


def geocode(
    query: str, run: str | None = None, client: PoliteClient | None = None, viewbox: list[float] | None = None
) -> tuple[Path, list[dict]]:
    """One Nominatim search (cached on disk by the client), saved raw. `viewbox` bounds the search."""
    client = client or nominatim_client()
    params = {"q": query, "format": "jsonv2", "limit": 8, "countrycodes": "in"}
    if viewbox:
        params |= {"viewbox": ",".join(str(x) for x in viewbox), "bounded": 1}
    r = client.get(NOMINATIM, params)
    res = r.json()
    raw = REPO_ROOT / "data" / "raw" / "osm" / (run or date.today().isoformat()) / "nominatim"
    slug = "".join(c.lower() if c.isalnum() else "_" for c in query).strip("_")[:80]
    p = _save(raw, f"{slug}.json", r.body, r.url, Manifest(), len(res), f"nominatim q={query}")
    return p, res


def load_places(villages_path: Path) -> list[dict]:
    """Villages plus towns (if fetched) for the farmer's place lookup; the backtest uses villages only."""
    towns = sorted(villages_path.parent.parent.glob("*/towns_overpass*.json"))
    return load_villages(villages_path) + (load_villages(towns[-1], kind="town") if towns else [])


def load_villages(path: Path, kind: str = "village") -> list[dict]:
    out = []
    for e in json.loads(path.read_text(encoding="utf-8")).get("elements", []):
        tags = e.get("tags", {})
        if "name" in tags:
            out.append(
                {
                    "village_id": f"osm_node_{e['id']}",
                    "name": tags["name"],
                    "name_kn": tags.get("name:kn"),
                    "lat": e["lat"],
                    "lon": e["lon"],
                    "source": "OSM",
                    "kind": tags.get("place", kind),
                }  # fmt: skip
            )
    return out
