"""F17 runs: build data products, score baselines/models on development data, log every run (protocol §6).

Every run folder under reports/storage/<run_id>/ gets config.yaml, git_commit.txt and data_snapshot.json
(write_provenance) plus metrics. reports/storage/ledger_v3.csv lists every protocol-v3 development run
(V1-V6);
the ledger refuses a 7th. The v1/v2 ledger (ledger.csv) is closed and kept for the record.
"""

from __future__ import annotations

import csv
import hashlib
import json
from datetime import UTC, datetime

import numpy as np
import pandas as pd

from maaru.backtest.provenance import write_provenance
from maaru.data.crops import storage_crops
from maaru.holdsell import DEV_END, INDEX, KMV, PANEL, PRICES, REPORTS, index_v3, targets
from maaru.holdsell import evaluate as E

LEDGER = REPORTS / "ledger_v3.csv"
MAX_DEV_RUNS = 6


def build_all(log=print, rebuild_kmv: bool = True) -> dict:
    """Protocol v3: KMV daily rows -> weekly members -> KMV index (index_v3). Rice is context only."""
    from maaru.data import kmv

    daily = kmv.build() if rebuild_kmv or not KMV.exists() else pd.read_parquet(KMV)
    wk, idx = index_v3.build_index(daily[daily["crop"] != "rice"])
    wk.to_parquet(PANEL, index=False)
    idx.to_parquet(INDEX, index=False)
    log(
        f"KMV rows {len(daily):,} to {daily['date'].max().date()}; "
        f"index weeks {int(idx['log_index'].notna().sum()):,}"
    )
    return {"kmv_rows": len(daily), "index_weeks": int(idx["log_index"].notna().sum())}


def target_rows() -> pd.DataFrame:
    idx = pd.read_parquet(INDEX)
    reg = {c["key"]: c for c in storage_crops()}
    parts = []
    for crop, g in idx.groupby("crop"):
        c = reg[crop]
        if not c.get("advise"):
            continue
        hs = tuple(c.get("horizons_weeks") and _months(c) or ())
        parts.append(targets.make_targets(g, horizons=hs))
    return pd.concat(parts, ignore_index=True)


FEATURES_CACHE = PANEL.parent / "features_storage_v3.parquet"
WEIGHTS_SHA256 = "8feeea31cab3cab8c2316afbf149491d78fa484c844aed1744e83cffc7fdc205"  # protocol v2.1


def run_inputs() -> list:
    """Every file a development run or release reads (hashed into data_snapshot.json)."""
    proc = PANEL.parent
    names = ("rain_district_daily", "reservoirs_ka", "msp", "climate_indices", "ceda_storage")
    extra = [proc / f"{n}.parquet" for n in names]
    files = [KMV, INDEX, PRICES, FEATURES_CACHE, REPORTS / "data" / "district_weights.csv", *extra]
    return [f for f in files if f.exists()]


def feature_rows(refresh: bool = False) -> pd.DataFrame:
    """Targets + every pre-registered feature family (protocol §5), point in time; cached to parquet."""
    if FEATURES_CACHE.exists() and not refresh:
        return pd.read_parquet(FEATURES_CACHE)
    from maaru.holdsell import context_features as CF
    from maaru.holdsell.model import add_price_features

    rows = add_price_features(target_rows(), pd.read_parquet(INDEX))
    issues = rows[["crop", "issue", "base_log"]].drop_duplicates(["crop", "issue"])
    frozen = REPORTS / "data" / "district_weights.csv"
    # frozen for the development cycle (protocol v1.2/v2.1): every ledger run uses exactly this file
    if not frozen.exists() or hashlib.sha256(frozen.read_bytes()).hexdigest() != WEIGHTS_SHA256:
        raise RuntimeError(f"{frozen} is missing or changed (expected sha256 {WEIGHTS_SHA256[:12]}...)")
    weights = pd.read_csv(frozen)
    for part in (
        CF.rain_features(issues, weights),
        CF.water_features(issues, weights)[0],
        CF.msp_features(issues),
        CF.arrivals_features(issues),
        CF.kmv_arrivals_features(issues),
    ):
        if not part.empty:
            rows = rows.merge(part, on=["crop", "issue"], how="left")
    clim = pd.read_parquet(PANEL.parent / "climate_indices.parquet")
    oni = clim[clim["series"] == "oni"].sort_values("available_at")
    iss = rows[["issue"]].drop_duplicates().sort_values("issue")
    m = pd.merge_asof(iss, oni[["available_at", "value"]], left_on="issue", right_on="available_at")
    rows = rows.merge(m[["issue", "value"]].rename(columns={"value": "oni"}), on="issue", how="left")
    from maaru.holdsell.analogs import enso_phase

    rows["enso"] = rows["oni"].map(enso_phase)
    rows.to_parquet(FEATURES_CACHE, index=False)
    return rows


def _months(c: dict) -> tuple[int, ...]:
    """Registry horizons are in weeks for display; the protocol's targets are in months (§3)."""
    months = {4: 1, 8: 2, 13: 3, 17: 4, 26: 6, 39: 9}
    return tuple(months[w] for w in c["horizons_weeks"] + c.get("research_horizons_weeks", []))


def _run_dir(kind: str):
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + f"_{kind}"
    out = REPORTS / run_id
    out.mkdir(parents=True, exist_ok=True)
    return run_id, out


def baselines(log=print):
    rows = target_rows()
    run_id, out = _run_dir("baselines")
    scores = []
    for name, fp in (("B0", E.fp_b0), ("B1", E.fp_b1), ("B2", E.fp_b2)):
        pred = E.walk_forward(rows, fp)
        s = E.score(pred).assign(model=name)
        scores.append(s)
        log(f"{name}: {len(pred):,} scored rows")
    sc = pd.concat(scores, ignore_index=True)
    sc.to_csv(out / "scores.csv", index=False)
    write_provenance(out, {"kind": "baselines", "dev_end": DEV_END}, run_inputs())
    (REPORTS / "LATEST_BASELINES").write_text(run_id, "utf-8")
    return out, sc


def ledger_count() -> int:
    if not LEDGER.exists():
        return 0
    with LEDGER.open(encoding="utf-8") as f:
        return sum(1 for _ in csv.DictReader(f))


def model_run(label: str, rows: pd.DataFrame, features: list[str], monotone: dict, note: str, log=print):
    """LightGBM candidate: walk-forward on all weekly issues, then recorded like every other candidate."""
    from maaru.holdsell.model import make_fp

    if ledger_count() >= MAX_DEV_RUNS:
        raise RuntimeError(f"protocol allows {MAX_DEV_RUNS} development runs; ledger is full")
    raw = E.walk_forward(rows, make_fp(features, monotone))
    return record_run(label, raw, features, monotone, note, log=log)


def first_mondays(df: pd.DataFrame) -> pd.DataFrame:
    """Protocol v3: all candidates are compared on first-Monday-of-month issues (the common subset)."""
    return df[df["issue"].dt.day <= 7]


def record_run(label: str, raw: pd.DataFrame, features: list[str], monotone: dict, note: str, log=print):
    """Calibrate (protocol §6), score on all rows and first-Monday issues, write files, add a ledger row."""
    if ledger_count() >= MAX_DEV_RUNS:
        raise RuntimeError(f"protocol allows {MAX_DEV_RUNS} development runs; ledger is full")
    from maaru.holdsell import calibrate

    run_id, out = _run_dir(f"model_{label}")
    pred = calibrate.apply(raw)
    sc = pd.concat([E.score(raw).assign(model=f"{label}_raw"), E.score(pred).assign(model=label)])
    sc.to_csv(out / "scores.csv", index=False)
    fm = E.score(first_mondays(pred)).assign(model=label)
    fm.to_csv(out / "scores_first_monday.csv", index=False)
    pred[["crop", "issue", "h", "target_end", "y", *E.QCOLS]].to_parquet(
        out / "predictions.parquet", index=False
    )
    # raw out-of-sample bands + scale: the live release calibrates from these exactly as calibrate.apply does
    raw[["crop", "issue", "h", "cutoff", "target_end", "y", "vol13", *E.QCOLS]].to_parquet(
        out / "predictions_raw.parquet", index=False
    )
    write_provenance(
        out,
        {"kind": "model", "label": label, "features": features, "monotone": monotone, "note": note},
        run_inputs(),
    )
    cal = sc[sc["model"] == label]
    pooled = float((cal["pinball"] * cal["n"]).sum() / cal["n"].sum())
    pooled_fm = float((fm["pinball"] * fm["n"]).sum() / fm["n"].sum())
    new = not LEDGER.exists()
    with LEDGER.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(
                [
                    "run_id",
                    "label",
                    "features",
                    "pooled_pinball",
                    "rows",
                    "pooled_pinball_first_monday",
                    "rows_first_monday",
                    "note",
                ]
            )
        w.writerow(
            [
                run_id,
                label,
                json.dumps(features),
                round(pooled, 6),
                int(cal["n"].sum()),
                round(pooled_fm, 6),
                int(fm["n"].sum()),
                note,
            ]
        )
    log(
        f"{label}: pooled pinball {pooled:.5f} on {int(cal['n'].sum()):,} rows; first-Monday "
        f"{pooled_fm:.5f} on {int(fm['n'].sum()):,}"
    )
    return out, sc


def base_rates(rows: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """'Did storing pay?' (research slice): for each crop, issue month and h, how often the sale-window index
    was above the issue level across past years with a realised label. Descriptive history, not a forecast."""
    r = rows.dropna(subset=["y"]).assign(
        month=lambda d: d["issue"].dt.month, year=lambda d: d["issue"].dt.year
    )
    yearly = r.groupby(["crop", "month", "h", "year"])["y"].median().reset_index()
    g = yearly.groupby(["crop", "month", "h"])
    out = g["y"].agg(
        years="size",
        share_up=lambda s: float((s > 0).mean()),
        median_log_change="median",
    )
    out["median_change_pct"] = 100 * (np.exp(out["median_log_change"]) - 1)
    out["first_year"] = g["year"].min()
    out["last_year"] = g["year"].max()
    yearly["change_pct"] = 100 * (np.exp(yearly["y"]) - 1)
    return out.reset_index(), yearly
