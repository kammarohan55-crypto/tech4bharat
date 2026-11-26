"""Weekly member series and the point-in-time Karnataka index per crop (F17 protocol §2).

- weekly price per member (market x variety) = median daily modal over the ISO week (Mon-Sun), outlier-flagged
  rows excluded;
- member at week w: reported in >=60% of the trailing 52 weeks and >=8 of the trailing 26 (weeks <= w-1);
- basis b_s,w = trailing-26-week median of (log p_s - log cross-sectional median), weeks <= w-1;
- index I_w = median over members observed at w of (log p_s,w - b_s,w); needs >=3 members, else NaN.
Everything that decides membership or basis uses only earlier weeks (shift(1)), so I_w is known once week w
ends. Market renames are NOT merged here (protocol: only after a person confirms them).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

MEMBER_FRAC_52 = 0.60
MEMBER_MIN_26 = 8
MIN_MEMBERS = 3


def week_start(d: pd.Series) -> pd.Series:
    return (d - pd.to_timedelta(d.dt.weekday, unit="D")).dt.normalize()


def weekly(prices: pd.DataFrame) -> pd.DataFrame:
    d = prices[~prices["outlier_flag"].astype(bool)] if "outlier_flag" in prices else prices
    d = d[d["modal_price"] > 0].assign(week=lambda x: week_start(x["date"]))
    w = d.groupby(["crop", "market", "variety", "week"], observed=True)["modal_price"].median()
    return w.rename("price").reset_index()


def crop_index(wk: pd.DataFrame) -> pd.DataFrame:
    """Index for ONE crop from its weekly member rows. Returns week, log_index, members, reporting."""
    P = np.log(wk.pivot_table(index="week", columns=["market", "variety"], values="price", aggfunc="median"))
    full = pd.date_range(P.index.min(), P.index.max(), freq="W-MON")
    P = P.reindex(full)
    rep = P.notna()
    frac52 = rep.rolling(52, min_periods=52).mean().shift(1)
    cnt26 = rep.rolling(26, min_periods=1).sum().shift(1)
    member = (frac52 >= MEMBER_FRAC_52) & (cnt26 >= MEMBER_MIN_26)
    dev = P.sub(P.median(axis=1), axis=0)
    basis = dev.rolling(26, min_periods=MEMBER_MIN_26).median().shift(1)
    adj = (P - basis).where(member & rep)
    n = adj.notna().sum(axis=1)
    out = pd.DataFrame(
        {
            "week": full,
            "log_index": adj.median(axis=1).where(n >= MIN_MEMBERS).to_numpy(),
            "members": n.to_numpy(),
            "reporting": rep.sum(axis=1).to_numpy(),
        }
    )
    return out


def build_index(prices: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    wk = weekly(prices)
    parts = []
    for crop, g in wk.groupby("crop"):
        idx = crop_index(g)
        idx.insert(0, "crop", crop)
        parts.append(idx)
    return wk, pd.concat(parts, ignore_index=True)
