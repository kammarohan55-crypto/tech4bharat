"""F17 runs: build data products, score baselines/models on development data, log every run (protocol §6).

Every run folder under reports/storage/<run_id>/ gets config.yaml, git_commit.txt and data_snapshot.json
(write_provenance) plus metrics. reports/storage/ledger.csv lists every development model run; the protocol
allows at most 6 (R1-R6) and the ledger refuses a 7th.
"""

from __future__ import annotations

import csv
import json
from datetime import UTC, datetime

import numpy as np
import pandas as pd

from maaru.backtest.provenance import write_provenance
from maaru.data.crops import storage_crops
from maaru.holdsell import DEV_END, INDEX, PANEL, PRICES, REPORTS, panel, prices, targets
from maaru.holdsell import evaluate as E

LEDGER = REPORTS / "ledger.csv"
MAX_DEV_RUNS = 6


def build_all(log=print, skip: tuple[str, ...] = ()) -> dict:
    rep = prices.build(log=log, skip=skip)
    wk, idx = panel.build_index(prices.load())
    wk.to_parquet(PANEL, index=False)
    idx.to_parquet(INDEX, index=False)
    rep["index_weeks"] = int(idx["log_index"].notna().sum())
    return rep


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
    write_provenance(out, {"kind": "baselines", "dev_end": DEV_END}, [PRICES, INDEX])
    (REPORTS / "LATEST_BASELINES").write_text(run_id, "utf-8")
    return out, sc


def ledger_count() -> int:
    if not LEDGER.exists():
        return 0
    with LEDGER.open(encoding="utf-8") as f:
        return sum(1 for _ in csv.DictReader(f))


def model_run(label: str, rows: pd.DataFrame, features: list[str], monotone: dict, note: str, log=print):
    from maaru.holdsell.model import make_fp

    if ledger_count() >= MAX_DEV_RUNS:
        raise RuntimeError(f"protocol allows {MAX_DEV_RUNS} development runs; ledger is full")
    run_id, out = _run_dir(f"model_{label}")
    pred = E.walk_forward(rows, make_fp(features, monotone))
    sc = E.score(pred).assign(model=label)
    sc.to_csv(out / "scores.csv", index=False)
    pred[["crop", "issue", "h", "target_end", "y", *E.QCOLS]].to_parquet(
        out / "predictions.parquet", index=False
    )
    write_provenance(
        out,
        {"kind": "model", "label": label, "features": features, "monotone": monotone, "note": note},
        [PRICES, INDEX],
    )
    pooled = float((sc["pinball"] * sc["n"]).sum() / sc["n"].sum())
    new = not LEDGER.exists()
    with LEDGER.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["run_id", "label", "features", "pooled_pinball", "rows", "note"])
        w.writerow([run_id, label, json.dumps(features), round(pooled, 6), int(sc["n"].sum()), note])
    log(f"{label}: pooled pinball {pooled:.5f} on {int(sc['n'].sum()):,} rows")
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
