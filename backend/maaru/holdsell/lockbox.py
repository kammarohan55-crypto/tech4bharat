"""F17 lockbox (protocol §3, §6, §8; D68, D71): opened ONCE, with the frozen spec, on a committed tree.

Lockbox rows = sale windows ending on or after LOCKBOX_START (2025-12-01) that have fully realised. The frozen
model continues its monthly walk-forward over those issues (training on labels that matured before each
cutoff, exactly as in development), bands are calibrated with the same rule (history = the development
run's raw out-of-sample predictions + earlier lockbox folds), and the B0/B1/B2 baselines are scored alongside.

Chronos-2 (S26, Apache-2.0, revision pinned) is the challenger and is scored ONLY here, because its
pretraining may cover the development period (D71). It forecasts the weekly log index zero-shot (no
covariates) from the history up to the week ending t-1; the sale-window value per quantile level is the median
of the predicted quantile across the window's weeks (an approximation of the window-median distribution,
stated in the report). It cannot drive advice until it has a post-release live record.

Slices: a development-enabled slice stays enabled only if, on the lockbox, its mean decision gain >= 0 and its
P10-P90 coverage >= 65% (§8). The runner refuses a second opening or an uncommitted tree.
"""

from __future__ import annotations

import json
import subprocess
from datetime import UTC, datetime

import numpy as np
import pandas as pd

from maaru.config import REPO_ROOT
from maaru.holdsell import DEV_END, INDEX, REPORTS
from maaru.holdsell import evaluate as E
from maaru.holdsell import gates as G
from maaru.holdsell.calibrate import apply as calibrate
from maaru.holdsell.model import make_fp
from maaru.holdsell.targets import QUANTILES

LOCKBOX_START = "2025-12-01"
FIRST_CUTOFF = "2025-05-01"  # earliest issue whose 6-month window can end in the lockbox
FLAG = REPORTS / "LOCKBOX_OPENED"
CHRONOS_DIR = REPO_ROOT / "data" / "raw" / "models" / "chronos-2" / "29ec3766d36d6f73f0696f85560a422f50e8498c"
MIN_LOCKBOX_COVERAGE = 0.65


class LockboxError(RuntimeError):
    pass


def _tree_dirty() -> bool:
    out = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "status", "--porcelain", "--", ".", ":!reports"],
        capture_output=True,
        text=True,
    ).stdout
    return bool(out.strip())


def preflight(model_run: str) -> dict:
    if FLAG.exists():
        raise LockboxError(f"the lockbox was already opened ({FLAG.read_text().strip()}); it opens once")
    if _tree_dirty():
        raise LockboxError(
            "uncommitted changes outside reports/: commit first (the lockbox needs a frozen spec)"
        )
    cfg = json.loads((REPORTS / model_run / "summary.json").read_text("utf-8"))
    if not (REPORTS / model_run / "predictions_raw.parquet").exists():
        raise LockboxError(f"{model_run} has no raw predictions")
    return cfg


def _chronos(rows: pd.DataFrame, issues: pd.DataFrame) -> pd.DataFrame:
    """Zero-shot Chronos-2 quantiles of y for each (crop, issue, h) in `issues`."""
    import torch
    from chronos import Chronos2Pipeline

    torch.manual_seed(20261126)
    pipe = Chronos2Pipeline.from_pretrained(str(CHRONOS_DIR), device_map="cpu")
    idx = pd.read_parquet(INDEX).dropna(subset=["log_index"])
    out = []
    keys = issues[["crop", "issue"]].drop_duplicates()
    ctx, meta = [], []
    for crop, t in keys.itertuples(index=False):
        s = idx[(idx["crop"] == crop) & (idx["week"] <= t - pd.Timedelta(days=7))].set_index("week")[
            "log_index"
        ]
        s = s.asfreq("W-MON")  # gaps stay NaN (Chronos-2 accepts missing context values; nothing is invented)
        if s.notna().sum() < 104:
            continue
        ctx.append(torch.tensor(s.to_numpy()[-1024:], dtype=torch.float32))
        meta.append((crop, t, s.index[-1]))
    horizon = 31  # weeks: covers the 6-month window end (h=6 -> about 30 weeks ahead)
    qs, _ = pipe.predict_quantiles(ctx, prediction_length=horizon, quantile_levels=list(QUANTILES))
    for (crop, t, last), q in zip(meta, qs, strict=True):
        q = q.squeeze(0).numpy() if q.ndim == 3 else q.numpy()  # (horizon, n_quantiles)
        steps = pd.date_range(last + pd.Timedelta(days=7), periods=horizon, freq="W-MON")
        sub = issues[(issues["crop"] == crop) & (issues["issue"] == t)]
        for _, r in sub.iterrows():
            m = (steps >= r["window_start"]) & (steps <= r["target_end"])
            if not m.any():
                continue
            row = {"crop": crop, "issue": t, "h": r["h"]}
            for j, ql in enumerate(QUANTILES):
                row[f"q{ql:g}"] = float(np.median(q[m, j]) - r["base_log"])
            out.append(row)
    res = pd.DataFrame(out)
    if not res.empty:
        res[E.QCOLS] = np.sort(res[E.QCOLS].to_numpy(), axis=1)
    return res


def open_lockbox(model_run: str, rows: pd.DataFrame, log=print) -> str:
    cfg = preflight(model_run)
    feats = cfg["features"]
    last_week = pd.read_parquet(INDEX)["week"].max()
    end = (last_week + pd.Timedelta(days=6)).date().isoformat()
    lock = rows[rows["target_end"] >= pd.Timestamp(LOCKBOX_START)]
    log(
        f"lockbox rows with realised y: {int(lock['y'].notna().sum()):,} "
        f"(windows ending {LOCKBOX_START} .. {end})"
    )

    # frozen model: continue the walk-forward over the lockbox issues; calibrate with dev raw history
    raw_lb = E.walk_forward(rows, make_fp(feats), end=end, start=FIRST_CUTOFF)
    raw_lb = raw_lb[raw_lb["target_end"] >= pd.Timestamp(LOCKBOX_START)]
    dev_raw = pd.read_parquet(REPORTS / model_run / "predictions_raw.parquet")
    both = pd.concat([dev_raw, raw_lb[dev_raw.columns.intersection(raw_lb.columns)]], ignore_index=True)
    model = calibrate(both)
    model = model[model["target_end"] >= pd.Timestamp(LOCKBOX_START)].merge(
        rows[["crop", "issue", "h", "base_log", "vol13"]],
        on=["crop", "issue", "h"],
        how="left",
        suffixes=("", "_r"),
    )
    basel = {}
    for name, fp in (("B0", E.fp_b0), ("B1", E.fp_b1), ("B2", E.fp_b2)):
        b = E.walk_forward(rows, fp, end=end, start=FIRST_CUTOFF)
        basel[name] = b[b["target_end"] >= pd.Timestamp(LOCKBOX_START)]
    chron = _chronos(rows, lock[["crop", "issue", "h", "window_start", "target_end", "base_log"]].dropna())
    chron = chron.merge(
        lock[["crop", "issue", "h", "y", "target_end"]], on=["crop", "issue", "h"], how="left"
    )

    scores = pd.concat(
        [
            E.score(model).assign(model="model"),
            *[E.score(b).assign(model=n) for n, b in basel.items()],
            E.score(chron).assign(model="chronos2") if not chron.empty else pd.DataFrame(),
        ],
        ignore_index=True,
    )
    bt = G.decision_backtest(model, basel["B1"], G.central_costs())
    dev_gates = json.loads((REPORTS / model_run / "gates.json").read_text("utf-8"))
    status = {}
    for crop, hs in dev_gates.items():
        status[crop] = {}
        for h, st in hs.items():
            sc = scores[(scores["model"] == "model") & (scores["crop"] == crop) & (scores["h"] == int(h))]
            cov = float(sc["cov_10_90"].iloc[0]) if len(sc) else float("nan")
            g = bt[bt["crop"] == crop]
            mean_gain = float((g["model_gain"] / g["price0"]).mean()) if len(g) else float("nan")
            ok = st == "enabled" and np.isfinite(cov) and cov >= MIN_LOCKBOX_COVERAGE and not mean_gain < 0
            status[crop][h] = "enabled" if ok else "research"

    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "_lockbox"
    out = REPORTS / run_id
    out.mkdir(parents=True, exist_ok=True)
    scores.to_csv(out / "scores.csv", index=False)
    bt.to_csv(out / "decision_backtest.csv", index=False)
    model.to_parquet(out / "predictions.parquet", index=False)
    if not chron.empty:
        chron.to_parquet(out / "chronos2_predictions.parquet", index=False)
    (out / "gates.json").write_text(json.dumps(status, indent=1), "utf-8")
    from maaru.backtest.provenance import write_provenance
    from maaru.holdsell.run import run_inputs

    write_provenance(
        out,
        {
            "kind": "lockbox",
            "model_run": model_run,
            "features": feats,
            "lockbox_start": LOCKBOX_START,
            "end": end,
            "chronos_revision": CHRONOS_DIR.name,
            "chronos_window_rule": "median over window weeks of each predicted quantile (approximation)",
        },
        run_inputs(),
    )
    FLAG.write_text(f"{run_id} (model {model_run}, dev end {DEV_END})", "utf-8")
    (REPORTS / "LATEST_GATES").write_text(run_id, "utf-8")
    log(f"lockbox opened once: {run_id}")
    return run_id
