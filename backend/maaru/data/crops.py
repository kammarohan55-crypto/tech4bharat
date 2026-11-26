"""Advisory crop list (config/crops.yaml) and the evidence report behind it (D38)."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import yaml

from maaru.config import REPO_ROOT

CROPS_PATH = REPO_ROOT / "config" / "crops.yaml"


def load_crops(path: Path = CROPS_PATH) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def advisory_crop_names(path: Path = CROPS_PATH) -> tuple[str, ...]:
    return tuple(c["name"] for c in load_crops(path)["advisory_crops"])


# ---- F17 storable-crop registry (config/storage_crops.yaml) ----
STORAGE_CROPS_PATH = REPO_ROOT / "config" / "storage_crops.yaml"


def storage_crops(path: Path = STORAGE_CROPS_PATH) -> list[dict]:
    """The F17 crop registry. Validates that keys are unique and no spelling maps to two crops."""
    crops = yaml.safe_load(path.read_text(encoding="utf-8"))["crops"]
    keys = [c["key"] for c in crops]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate crop key in storage_crops.yaml")
    seen: dict[str, str] = {}
    for c in crops:
        if not c.get("names"):
            raise ValueError(f"{c['key']}: no data.gov.in names")
        for n in c["names"]:
            if n.lower() in seen:
                raise ValueError(f"name {n!r} maps to both {seen[n.lower()]} and {c['key']}")
            seen[n.lower()] = c["key"]
    return crops


def storage_crop_aliases(path: Path = STORAGE_CROPS_PATH) -> dict[str, str]:
    """Every data.gov.in spelling (lower-cased) -> canonical crop key, across old and new names."""
    return {n.lower(): c["key"] for c in storage_crops(path) for n in c["names"]}


def canonical_crop(name: str, path: Path = STORAGE_CROPS_PATH) -> str | None:
    """Canonical key for a data.gov.in commodity spelling (case-insensitive), or None if not registered."""
    return storage_crop_aliases(path).get(str(name).strip().lower())


def storage_crop_names(path: Path = STORAGE_CROPS_PATH) -> list[str]:
    """All spellings to fetch (old and new), registry order."""
    return [n for c in storage_crops(path) for n in c["names"]]


def crop_scan(
    dates: list[str],
    out_md: Path,
    cluster_districts: list[str],
    run_label: str,
    state: str = "Karnataka",
    **common,
) -> tuple[list[dict], list[dict]]:
    """Rank commodities by how many cluster and statewide mandis reported them.

    Each date is fetched with the verified split method (D37/D42), so busy days (> 1 page) are complete;
    the per-date verification is written into the report."""
    from maaru.config import settings
    from maaru.data.ogd import fetch_split_complete

    rid = settings().data_gov_in_history_resource_id
    cluster = {d.lower() for d in cluster_districts}
    rows, state_m, cluster_m, checks = defaultdict(int), defaultdict(set), defaultdict(set), []
    for d in dates:
        r = fetch_split_complete(
            source_id="S3b", resource_id=rid, filters={"State": state, "Arrival_Date": d},
            sort_key="Commodity", filter_key="Commodity", record_field="Commodity",
            run_label=run_label, **common,
        )  # fmt: skip
        checks.append(
            {"date": d, "total": r.total, "rows": r.rows, "distinct": r.distinct, "complete": r.complete}
        )
        for rec in r.records():
            c = rec["Commodity"]
            rows[c] += 1
            state_m[c].add(rec["Market"])
            if str(rec["District"]).lower() in cluster:
                cluster_m[c].add(rec["Market"])
    ranked = sorted(rows, key=lambda c: (-len(cluster_m[c]), -len(state_m[c]), c))
    table = [
        {
            "commodity": c,
            "rows": rows[c],
            "statewide_mandis": len(state_m[c]),
            "cluster_mandis": len(cluster_m[c]),
        }
        for c in ranked
    ]
    ok = all(c["complete"] for c in checks)
    md = [
        "# Crop scan: which commodities Karnataka mandis actually report",
        "",
        f"S3b, filters State={state} + one Arrival_Date per query, {len(dates)} dates "
        f"({dates[-1]} → {dates[0]}), {sum(rows.values()):,} rows, {len(rows)} commodities. "
        f"Raw pages under `data/raw/s3b/{run_label}/`, all in data/manifest.json. Busy days were "
        "fetched with the verified split method (sort by commodity + boundary re-fetch). "
        f"Verification: **{'all dates complete' if ok else 'NOT all dates complete'}** "
        "(rows = API total and all rows distinct, per date below).",
        f"Cluster districts (config/crops.yaml): {', '.join(cluster_districts)}.",
        "Limitation: one season (these dates only).",
        "",
        "| rank | commodity | rows | statewide mandis | cluster mandis |",
        "|---|---|---|---|---|",
    ]
    md += [
        f"| {i} | {r['commodity']} | {r['rows']} | {r['statewide_mandis']} | {r['cluster_mandis']} |"
        for i, r in enumerate(table[:25], 1)
    ]
    md += [
        "",
        "## Per-date verification",
        "",
        "| date | API total | rows | distinct | complete |",
        "|---|---|---|---|---|",
    ]
    md += [
        f"| {c['date']} | {c['total']} | {c['rows']} | {c['distinct']} | {c['complete']} |" for c in checks
    ]
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text(chr(10).join(md) + chr(10), encoding="utf-8")
    return table, checks
