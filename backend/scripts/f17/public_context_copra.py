"""Retrospective rain-deficit sign checks using pre-2015 copra weights and F17 development outcomes."""

import numpy as np
import pandas as pd
from public_context_apy import REPORT, ROOT, fingerprint, sign_summary, write_json

from maaru.data.context.rain import canonical_district
from maaru.holdsell import DEV_END, TEST_START
from maaru.holdsell.context_features import NORMAL_YEARS


def weighted_rain():
    weights_file = ROOT / "reports/storage/data/district_weights_kmv_2002_2014.csv"
    rain_file = ROOT / "data/processed/rain_district_daily.parquet"
    weights = pd.read_csv(weights_file).query("crop == 'copra'")
    if set(weights.weights_source) != {"KMV 2002-2014"} or not np.isclose(weights.weight.sum(), 1):
        raise ValueError("Expected frozen pre-evaluation copra weights summing to one")
    weights = weights.set_index("district").weight.rename(index={"Bagalakot": "Bagalkote"})
    rain = pd.read_parquet(rain_file, filters=[("date", "<", pd.Timestamp(DEV_END))])
    if (rain.available_at - rain.date != pd.Timedelta(days=6)).any():
        raise ValueError("Rain availability differs from the F17 lag")
    rain["district"] = rain.district.map(canonical_district)
    levels = rain.pivot(index="date", columns="district", values="rain_mm").sort_index()
    levels = levels.loc[:, weights.index].asfreq("D")
    daily = levels.mul(weights, axis="columns").sum(axis=1, min_count=len(weights))
    return daily, {p.relative_to(ROOT).as_posix(): fingerprint(p) for p in [weights_file, rain_file]}


def departure(rain, reference, lag_min, lag_max):
    start = reference - pd.Timedelta(days=lag_max)
    end = reference - pd.Timedelta(days=lag_min)
    current = rain.loc[start:end]
    if current.count() != (end - start).days + 1:
        return None
    normals = []
    for k in range(1, NORMAL_YEARS + 1):
        a, b = start - pd.DateOffset(years=k), end - pd.DateOffset(years=k)
        history = rain.loc[a:b]
        if history.count() >= 0.9 * ((b - a).days + 1):
            normals.append(history.sum())
    return (
        float(current.sum() / np.mean(normals) - 1) if len(normals) >= 10 and np.mean(normals) > 0 else None
    )


def main():
    path = ROOT / "data/processed/features_storage_v3.parquet"
    targets = pd.read_parquet(
        path,
        columns=["crop", "h", "issue", "target_end", "y"],
        filters=[
            ("crop", "=", "copra"),
            ("issue", ">=", pd.Timestamp(TEST_START)),
            ("target_end", "<=", pd.Timestamp(DEV_END)),
        ],
    )
    targets = targets[(targets.issue.dt.day <= 7) & (targets.issue.dt.dayofweek == 0)].dropna(subset=["y"])
    rain, sources = weighted_rain()
    sources[path.relative_to(ROOT).as_posix()] = fingerprint(path)
    outputs = []
    rows = []
    for label, lo, hi in [("rain_0_12_dep", 0, 365), ("rain_12_24_dep", 365, 730)]:
        departures = {i: departure(rain, i - pd.Timedelta(days=7), lo, hi) for i in targets.issue.unique()}
        joined = targets.assign(departure=targets.issue.map(departures)).dropna(subset=["departure"])
        for horizon, group in joined.groupby("h"):
            deficit = group[group.departure < 0]
            # Same year-block convention as the project's development evaluator (issue year).
            summary = sign_summary(deficit.issue.dt.year, deficit.y)
            base = sign_summary(group.issue.dt.year, group.y)
            outputs.append(
                {
                    "driver": label,
                    "horizon_months": int(horizon),
                    "deficit_issues": len(deficit),
                    "eligible_issues": len(group),
                    "all_issues_price_rise_share": base["share_expected_sign"],
                    **summary,
                }
            )
        rows.append(joined.assign(driver=label)[["issue", "h", "target_end", "y", "driver", "departure"]])
    joined_file = REPORT / "copra_rain_comparisons.csv"
    pd.concat(rows).sort_values(["issue", "h", "driver"]).to_csv(
        joined_file, index=False, lineterminator="\n"
    )
    report = {
        "status": "development_descriptive_only",
        "farmer_story_eligible": False,
        "development_target_end_cutoff": DEV_END,
        "evaluation_starts": TEST_START,
        "method": (
            "Monthly first-Monday F17 development issues. For each protocol rain window and horizon "
            "report positive future index changes among deficits, ties separately, and the "
            "unconditional rise share. Whole issue years resampled 1,000 times for a 90% percentile "
            "interval. Nine months is research only. Windows and horizons overlap. These descriptive "
            "rates are not adjusted for seasonality, confounding or multiple comparisons."
        ),
        "rain": (
            "ERA5 daily rainfall weighted by KMV copra arrival shares from 2002–2014, with identical "
            "district names reconciled. The current rain span must have complete days and districts. "
            "The last rain day is issue minus seven days, known by issue minus one day under the "
            "protocol. The normal uses up to twenty preceding same-calendar windows, at least ten "
            "with 90% day coverage."
        ),
        "inputs": sources,
        "comparisons_file": joined_file.name,
        "comparisons_sha256": fingerprint(joined_file),
        "results": outputs,
    }
    write_json("copra_chain.json", report)
    print(f"{len(outputs)} descriptive lag/horizon comparisons, using development targets only")


if __name__ == "__main__":
    main()
