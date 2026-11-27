"""Pre-registered gates per crop x horizon (F17 protocol §8) and the decision backtest in rupees.

F1  P50 MAE >= 5% better than the best of B0/B1/B2, 90% bootstrap CI lower bound of the improvement > 0.
F2  calibrated P10-P90 coverage in [0.75, 0.85] and P(y < P10) in [0.05, 0.15].
D1  at the central cost-grid point: the model hold rule vs selling now has mean gain > 0 with the CI lower
    bound > 0 and median >= 0, false holds <= 20%, >= 30 independent episodes (crop x calendar month x year,
    first-Monday issues), and mean gain >= the seasonal (B1) rule.
Bootstrap: crop-year blocks, 1,000 resamples, seed fixed. Index-level decisions (state index price).
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from maaru.config import get_assumption
from maaru.holdsell import REPORTS
from maaru.holdsell.decide import Costs, gain

if TYPE_CHECKING:
    from maaru.holdsell.storage_rules import StorageRule

N_BOOT, SEED = 1000, 20261126


def _block_boot(values: pd.Series, blocks: pd.Series, stat=np.mean) -> tuple[float, float]:
    rng = np.random.default_rng(SEED)
    keys = blocks.unique()
    groups = {k: values[blocks == k].to_numpy() for k in keys}
    res = []
    for _ in range(N_BOOT):
        pick = rng.choice(keys, size=len(keys), replace=True)
        res.append(stat(np.concatenate([groups[k] for k in pick])))
    return float(np.quantile(res, 0.05)), float(np.quantile(res, 0.95))


def central_costs(crop: str | None = None) -> Costs:
    """Central cost-grid point (D72). With a crop whose storage loss is sourced (assumptions.yaml
    storage_loss.<crop>, protocol v3 section 7), that loss replaces the grid's; otherwise the grid centre
    stays.
    central_costs() with no crop is exactly the v2 cost point."""
    g = get_assumption("storage_advisor.cost_grid").value
    mid = {k: v[len(v) // 2] for k, v in g.items()}
    loss = mid["loss_pct_per_month"] / 100
    labels: tuple[str, ...] = ("cost grid central point (design sensitivity values, not observed)",)
    if crop is not None:
        from maaru.holdsell.storage_rules import sourced_loss

        s = sourced_loss(crop)
        if s is not None:
            loss = s.pct_per_month / 100
            labels = (
                "commission, rent and interest: cost grid central point "
                "(design sensitivity values, not observed)",
                f"storage loss {s.pct_per_month:g}%/month for {crop} ({s.status}: {s.source})",
            )
        else:
            labels = (
                *labels,
                f"storage loss for {crop} not sourced: grid centre {mid['loss_pct_per_month']:g}%/month",
            )
    return Costs(
        commission=mid["commission_pct"] / 100,
        loss_per_month=loss,
        rent_per_month=float(mid["rent_inr_per_q_month"]),
        interest_per_month=mid["interest_pct_per_month"] / 100,
        labels=labels,
    )


def central_costs_by_crop(crops: Iterable[str]) -> dict[str, Costs]:
    """crop -> central_costs(crop), for decision_backtest(costs_by_crop=...)."""
    return {c: central_costs(c) for c in crops}


def forecast_gates(model: pd.DataFrame, baselines: dict[str, pd.DataFrame]) -> dict:
    """model / baselines: walk-forward predictions with y and q-columns on development rows."""
    out = {}
    key = ["crop", "issue", "h"]
    m = model.dropna(subset=["y", "q0.5"])
    for (crop, h), g in m.groupby(["crop", "h"]):
        errs = {}
        for name, b in baselines.items():
            bb = b[(b["crop"] == crop) & (b["h"] == h)][[*key, "q0.5"]].rename(columns={"q0.5": "b"})
            j = g.merge(bb, on=key, how="inner").dropna(subset=["b"])
            if len(j):
                errs[name] = j
        if not errs:
            continue
        best = min(errs, key=lambda n: np.abs(errs[n]["y"] - errs[n]["b"]).mean())
        j = errs[best]
        d = np.abs(j["y"] - j["b"]) - np.abs(j["y"] - j["q0.5"])  # >0 = model better
        mae_b = float(np.abs(j["y"] - j["b"]).mean())
        mae_m = float(np.abs(j["y"] - j["q0.5"]).mean())
        lo, _ = _block_boot(d, j["issue"].dt.year)
        cov = float(((g["y"] >= g["q0.1"]) & (g["y"] <= g["q0.9"])).mean())
        below = float((g["y"] < g["q0.1"]).mean())
        f1 = mae_m <= 0.95 * mae_b and lo > 0
        f2 = 0.75 <= cov <= 0.85 and 0.05 <= below <= 0.15
        out[(crop, int(h))] = {
            "best_baseline": best,
            "mae_model": mae_m,
            "mae_best_baseline": mae_b,
            "improvement_ci90_low": lo,
            "coverage_80": cov,
            "below_p10": below,
            "F1": bool(f1),
            "F2": bool(f2),
            "n": int(len(g)),
        }
    return out


def decision_backtest(
    model: pd.DataFrame,
    b1: pd.DataFrame,
    costs: Costs,
    *,
    costs_by_crop: Mapping[str, Costs] | None = None,
    storage: Mapping[str, StorageRule] | None = None,
) -> pd.DataFrame:
    """Episodes = first-Monday issues where every horizon's window has a realised index value.

    costs_by_crop (optional): per-crop costs (e.g. central_costs_by_crop); crops not in it use `costs`.
    storage (optional, protocol v3 section 7): crop -> StorageRule (storage_rules.storage_rules()).
    Horizons the rule blocks for the issue month (beyond_safe_storage / not_storable_now) are not holdable
    by either rule and are left out of the oracle. Crops not in it have no limits.
    With neither argument the result is the v2 backtest."""
    if "base_log" not in model or model["base_log"].isna().any():
        raise ValueError(
            "decision backtest needs base_log on every model row (rupee costs need rupee prices)"
        )
    rows = []
    first_monday = model["issue"].dt.day <= 7
    mm = model[first_monday]
    for (crop, t), g in mm.groupby(["crop", "issue"]):
        if g["y"].isna().any():
            continue
        price0 = float(np.exp(g["base_log"].iloc[0]))  # index level at issue, Rs/q
        c = costs_by_crop.get(crop, costs) if costs_by_crop is not None else costs
        rule = storage.get(crop) if storage is not None else None

        def holdable(h, rule=rule, t=t) -> bool:
            return rule is None or not rule.blocks(h, t.month)

        def best_hold(src: pd.DataFrame, price0=price0, c=c, holdable=holdable) -> tuple[int | None, float]:
            best = (None, 0.0)
            for _, r in src.iterrows():
                if not holdable(r["h"]):
                    continue
                p10 = gain(price0 * np.exp(r["q0.1"]), price0, r["h"], c)
                if p10 > best[1] or (p10 == best[1] and best[0] is not None and r["h"] < best[0]):
                    best = (int(r["h"]), p10) if p10 > 0 else best
            return best

        h_m, _ = best_hold(g)
        bsrc = b1[(b1["crop"] == crop) & (b1["issue"] == t)]
        h_s, _ = best_hold(bsrc) if not bsrc.empty else (None, 0.0)
        real = {
            int(r["h"]): gain(price0 * np.exp(r["y"]), price0, r["h"], c)
            for _, r in g.iterrows()
            if holdable(r["h"])
        }
        rows.append(
            {
                "crop": crop,
                "issue": t,
                "model_h": h_m,
                "model_gain": real.get(h_m, 0.0) if h_m else 0.0,
                "seasonal_h": h_s,
                "seasonal_gain": real.get(h_s, 0.0) if h_s else 0.0,
                "price0": price0,
                "best_possible": max([0.0, *real.values()]),
            }
        )
    return pd.DataFrame(rows)


def decision_gates(bt: pd.DataFrame) -> dict:
    out = {}
    for crop, g in bt.groupby("crop"):
        holds = g[g["model_h"].notna()]
        gains_pct = 100 * g["model_gain"] / g["price0"]
        lo, _ = _block_boot(gains_pct, g["issue"].dt.year)
        false_holds = float((holds["model_gain"] < 0).mean()) if len(holds) else 0.0
        ok = (
            gains_pct.mean() > 0
            and lo > 0
            and gains_pct.median() >= 0
            and false_holds <= 0.20
            and len(g) >= 30
            and g["model_gain"].mean() >= g["seasonal_gain"].mean()
        )
        out[crop] = {
            "episodes": int(len(g)),
            "holds": int(len(holds)),
            "mean_gain_pct": float(gains_pct.mean()),
            "median_gain_pct": float(gains_pct.median()),
            "ci90_low_pct": lo,
            "false_hold_rate": false_holds,
            "seasonal_mean_gain_pct": float((100 * g["seasonal_gain"] / g["price0"]).mean()),
            "oracle_mean_gain_pct": float((100 * g["best_possible"] / g["price0"]).mean()),
            "D1": bool(ok),
        }
    return out


def write(run_dir, fg: dict, dg: dict) -> dict:
    """gates.json: crop -> {h: 'enabled' | 'research'}; a slice is enabled only if F1, F2 and D1 pass."""
    status: dict[str, dict[str, str]] = {}
    for (crop, h), r in fg.items():
        ok = r["F1"] and r["F2"] and dg.get(crop, {}).get("D1", False)
        status.setdefault(crop, {})[str(h)] = "enabled" if ok else "research"
    (run_dir / "gates.json").write_text(json.dumps(status, indent=1), "utf-8")
    pd.DataFrame([{"crop": c, "h": h, **r} for (c, h), r in fg.items()]).to_csv(
        run_dir / "forecast_gates.csv", index=False
    )
    pd.DataFrame([{"crop": c, **r} for c, r in dg.items()]).to_csv(
        run_dir / "decision_gates.csv", index=False
    )
    (REPORTS / "LATEST_GATES").write_text(run_dir.name, "utf-8")
    return status
