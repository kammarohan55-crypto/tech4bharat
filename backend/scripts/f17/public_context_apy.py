"""Reconcile official DES data with the national CSV mirror. Describe historical paddy links."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports/data/public_context"
SOURCE = json.loads((REPORT / "sources.json").read_bytes())
APY_NAMES = {
    "Mysuru": "MYSORE",
    "Ballari": "BELLARY",
    "Davanagere": "DAVANGERE",
    "Chikkamagaluru": "CHIKMAGALUR",
    "Vijayapura": "BIJAPUR",
    "Bagalkote": "BAGALKOT",
    "Kalaburagi": "GULBARGA",
    "Belagavi": "BELGAUM",
}


def write_json(name, report):
    (REPORT / name).write_text(json.dumps(report, allow_nan=False, indent=2) + "\n", encoding="utf-8")


def fingerprint(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sign_summary(groups, signed_products):
    """90% percentile interval for the observed success share, resampling whole crop years."""
    paired = pd.DataFrame({"year": np.asarray(groups), "product": np.asarray(signed_products)}).dropna()
    informative = paired[paired["product"] != 0]
    ties = len(paired) - len(informative)
    if informative.empty:
        return {"seasons": 0, "comparisons": 0, "ties": ties, "share_expected_sign": None, "ci90": None}
    grouped = (
        informative.assign(success=informative["product"] > 0)
        .groupby("year")["success"]
        .agg(["sum", "count"])
    )
    blocks = grouped.to_numpy()
    rng = np.random.default_rng(17)
    samples = blocks[rng.integers(0, len(blocks), size=(1000, len(blocks)))].sum(axis=1)
    ci = np.quantile(samples[:, 0] / samples[:, 1], [0.05, 0.95]).tolist() if len(blocks) > 1 else None
    return {
        "seasons": len(grouped),
        "comparisons": len(informative),
        "ties": ties,
        "share_expected_sign": float((informative["product"] > 0).mean()),
        "ci90": ci,
    }


def official_observations():
    records = []
    for entry in SOURCE["files"]:
        if entry["source_id"] != "DES-APY":
            continue
        path = ROOT / entry["path"]
        if fingerprint(path) != entry["sha256"]:
            raise ValueError(f"Source changed: {path}")
        if path.suffix == ".csv":
            mirror = pd.read_csv(path)
        else:
            page = json.loads(path.read_bytes())
            if int(page["count"]) != len(page["records"]) or page["status"] != "ok":
                raise ValueError(f"Incomplete OGD page: {path}")
            records.extend(page["records"])
    frame = pd.DataFrame(records)
    if (
        len(records) != int(page["total"])
        or set(frame["state_name"]) != {"Karnataka"}
        or set(frame["crop"]) != {"Rice"}
    ):
        raise ValueError("OGD pages are incomplete or contain other crops or states")
    frame = frame.rename(columns={"area_": "area_ha", "production_": "production_tonnes"})
    keys = ["district_name", "crop_year", "season"]
    frame = frame.set_index(keys, verify_integrity=True).sort_index()
    m = mirror[(mirror.State_Name == "Karnataka") & (mirror.Crop == "Rice")]
    m = m.assign(district_name=m.District_Name, crop_year=m.Crop_Year, season=m.Season.str.strip())
    m = m.set_index(keys, verify_integrity=True).sort_index()
    if (
        not frame.index.equals(m.index)
        or not np.array_equal(frame.area_ha, m.Area)
        or not np.array_equal(frame.production_tonnes, m.Production)
    ):
        raise ValueError("Official data disagree with the mirror on district-season-year, area or production")
    if frame[["area_ha", "production_tonnes"]].isna().any().any() or (frame.area_ha <= 0).any():
        raise ValueError("Missing observations or nonpositive harvested area")
    frame["derived_yield_kg_per_ha"] = 1000 * frame.production_tonnes / frame.area_ha
    return frame.reset_index(), page["updated_date"]


def water_for_command(water, reservoirs, issue):
    reference = issue - pd.Timedelta(days=7)
    usable = water[
        (water.date <= reference) & (water.available_at <= issue) & water.reservoir.isin(reservoirs)
    ]
    latest = usable[usable.date >= reference - pd.Timedelta(days=7)].sort_values("date")
    latest = latest.drop_duplicates("reservoir", keep="last").set_index("reservoir")
    if set(latest.index) != set(reservoirs):
        return None
    capacity = usable.groupby("reservoir").live_capacity_tmc.max()
    if (capacity <= 0).any():
        return None
    return {
        "water_fraction": float(latest.live_capacity_tmc.sum() / capacity.sum()),
        "oldest_water_date": latest.date.min().date().isoformat(),
        "latest_water_available_at": latest.available_at.max().date().isoformat(),
    }


def paddy_chain(frame):
    map_path = ROOT / "config/reservoir_command.yaml"
    cfg = yaml.safe_load(map_path.read_text(encoding="utf8"))
    water_path = ROOT / "data/processed/reservoirs_ka.parquet"
    water = pd.read_parquet(water_path, columns=["reservoir", "date", "available_at", "live_capacity_tmc"])
    water = water.dropna()
    kharif = frame[frame.season == "Kharif"]
    years = range(int(kharif.crop_year.min()), int(kharif.crop_year.max()) + 1)
    analyses = []
    for name, command in cfg["commands"].items():
        # Vijayanagara split from Bellary in 2021, after the entire DES archive.
        districts = [APY_NAMES.get(d, d.upper()) for d in command["districts"] if d != "Vijayanagara"]
        rows = []
        for year in years:
            district_rows = kharif[(kharif.crop_year == year) & kharif.district_name.isin(districts)]
            if set(district_rows.district_name) != set(districts):
                continue
            issue = pd.Timestamp(f"{year}-{cfg['sowing_decision_dates'][0]}")
            levels = water_for_command(water, command["reservoirs"], issue)
            rows.append(
                {
                    "year": year,
                    "as_of": issue.date().isoformat(),
                    "area_ha": float(district_rows.area_ha.sum()),
                    "production_tonnes": float(district_rows.production_tonnes.sum()),
                    "water_fraction": None,
                    **(levels or {}),
                }
            )
        g = pd.DataFrame(rows).set_index("year").reindex(years)
        delta = g[["area_ha", "production_tonnes", "water_fraction"]].diff()
        analyses.append(
            {
                "command": name,
                "districts_in_archive": districts,
                "water_to_area": sign_summary(delta.index, delta.water_fraction * delta.area_ha),
                "area_to_production": sign_summary(delta.index, delta.area_ha * delta.production_tonnes),
                "annual_observations": rows,
            }
        )
    return {
        "status": "retrospective_descriptive_only",
        "farmer_story_eligible": False,
        "map_human_checked": cfg["human_checked"],
        "method": (
            "Direction of year-on-year changes within each command. Include consecutive complete "
            "Kharif district sets only. Water uses summed live storage divided by summed maximum live "
            "storage observed through the issue cutoff. Require all command reservoirs within seven "
            "days of the issue-minus-seven-day reference. Commands can overlap and are never pooled. "
            "The 90% interval resamples whole crop years 1,000 times. Ties are reported separately."
        ),
        "timing_limit": (
            "31 August is the protocol's design date. District-specific planting or canal-release "
            "dates were not observed. DES reports district-wide crop areas, including irrigated and "
            "other land. This association cannot establish water caused the area change."
        ),
        "production_to_price": {
            "status": "unavailable",
            "reason": (
                "No crop-year-specific publication dates for DES production. The series ends in 2014 "
                "before the F17 development evaluation begins. No production estimate was backdated "
                "into a forecast."
            ),
        },
        "map_sha256": fingerprint(map_path),
        "water_sha256": fingerprint(water_path),
        "commands": analyses,
    }


def main():
    frame, updated = official_observations()
    rows_file = REPORT / "karnataka_rice_district_season.csv"
    frame.to_csv(rows_file, index=False, lineterminator="\n")
    write_json(
        "paddy_apy.json",
        {
            "source": (
                "Directorate of Economics and Statistics, Ministry of Agriculture and Farmers "
                "Welfare; OGD India"
            ),
            "source_url": "https://www.data.gov.in/resource/district-wise-season-wise-crop-production-statistics-1997",
            "unit_source": "https://www.data.gov.in/catalog/district-wise-season-wise-crop-production-statistics-0",
            "crop_as_published": "Rice",
            "state": "Karnataka",
            "rows": len(frame),
            "districts": int(frame.district_name.nunique()),
            "years": [int(frame.crop_year.min()), int(frame.crop_year.max())],
            "season_counts": frame.season.value_counts().to_dict(),
            "area_unit": "hectares",
            "production_unit": "tonnes",
            "yield_unit": "kg per hectare, derived as 1000 times production divided by area",
            "official_api_updated_at": updated,
            "observed_at": "2026-11-28",
            "individual_release_dates": None,
            "mirror_comparison": (
                "All district-season-year keys, area and production values match both official API "
                "pages exactly."
            ),
            "records_file": rows_file.name,
            "records_sha256": fingerprint(rows_file),
            "sources_file": "sources.json",
            "historical_forecast_eligible": False,
        },
    )
    write_json("paddy_chain.json", paddy_chain(frame))
    print(f"{len(frame)} official Karnataka rice rows matched the mirror")


if __name__ == "__main__":
    main()
