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
