"""Protocol v3 section 7, decision rule (b): the seasonal rule, evaluated like rule (a) in rupees.

Rule (b) at issue t: among the crop's horizons that its storage rule allows for t's month, hold to the window
with the largest B1 *median* gain at the crop's own costs, if that gain is > 0; otherwise sell now. B1 is the
seasonal median fitted on training years only (walk-forward), so the rule never sees the outcome it is judged
on. Episodes are first-Monday issues where every horizon has a realised outcome (same as
gates.decision_backtest). The output has the columns gates.decision_gates expects; rule (b) is compared with
selling now (seasonal_gain = 0)."""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np
import pandas as pd

from maaru.holdsell.decide import Costs, gain


def seasonal_rule_backtest(
    b1: pd.DataFrame,
    rows: pd.DataFrame,
    costs_by_crop: Mapping[str, Costs],
    storage: Mapping | None = None,
    default_costs: Costs | None = None,
) -> pd.DataFrame:
    """b1: walk-forward B1 predictions (crop, issue, h, q0.5); rows: crop, issue, h, y, base_log."""
    d = b1[["crop", "issue", "h", "q0.5"]].merge(
        rows[["crop", "issue", "h", "y", "base_log"]], on=["crop", "issue", "h"]
    )
    d = d[d["issue"].dt.day <= 7]
    out = []
    for (crop, t), g in d.groupby(["crop", "issue"]):
        if g["y"].isna().any() or g["base_log"].isna().any():
            continue
        c = costs_by_crop.get(crop, default_costs)
        if c is None:
            continue
        rule = (storage or {}).get(crop)
        price0 = float(np.exp(g["base_log"].iloc[0]))
        best_h, best_g = None, 0.0
        for _, r in g.sort_values("h").iterrows():
            h = int(r["h"])
            if rule is not None and rule.blocks(h, t.month):
                continue
            if not np.isfinite(r["q0.5"]):
                continue
            gm = gain(price0 * np.exp(r["q0.5"]), price0, h, c)
            if gm > best_g:
                best_h, best_g = h, gm
        real = {int(r["h"]): gain(price0 * np.exp(r["y"]), price0, int(r["h"]), c) for _, r in g.iterrows()}
        allowed = [h for h in real if rule is None or not rule.blocks(h, t.month)]
        out.append(
            {
                "crop": crop,
                "issue": t,
                "model_h": best_h,
                "model_gain": real.get(best_h, 0.0) if best_h else 0.0,
                "seasonal_h": None,
                "seasonal_gain": 0.0,  # rule (b) is compared with selling now
                "price0": price0,
                "best_possible": max([0.0, *[real[h] for h in allowed]]),
            }
        )
    return pd.DataFrame(out)
