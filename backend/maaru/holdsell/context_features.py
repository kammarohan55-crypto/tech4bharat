"""Point-in-time context features (F17 protocol §4-§5): rain, water, MSP, arrivals.

Every value at issue t uses rows with available_at <= t. Reference date r = t - 7 days (all daily context
series here have a lag of <= 7 days). Climate "normals" are trailing (the previous NORMAL_YEARS years),
never a fixed normal period that would include future years.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import yaml

from maaru.config import REPO_ROOT
from maaru.data.context.rain import canonical_district
from maaru.data.crops import storage_crops

PROC = REPO_ROOT / "data" / "processed"
NORMAL_YEARS = 20
WATER_ANOM_YEARS = 10
RAIN = ["sw_dep", "ne_dep", "rain_0_12_dep", "rain_12_24_dep"]
WATER = ["water_frac", "water_anom", "water_sowing"]
MSP = ["msp_gap", "msp_yoy"]
ARRIVALS = ["arr_4w_anom", "arr_26w_anom"]
ARR_NORM_YEARS = 5  # short trailing norm: limits drift from the number of reporting markets changing
MONOTONE = {
    "sw_dep": -1,
    "ne_dep": -1,
    "rain_0_12_dep": -1,
    "rain_12_24_dep": -1,
    "water_frac": -1,
    "water_anom": -1,
    "water_sowing": -1,
    "msp_gap": -1,
    "arr_4w_anom": -1,
    "arr_26w_anom": -1,
}


def district_weights(pre_test_end: str = "2014-12-31") -> pd.DataFrame:
    """Crop x district share of arrivals. KMV arrivals before the test period (2002-2014) where available
    (pre-registered: weights must not use test-period data); otherwise S1 (2021+, labelled)."""
    rows = []
    kmv = PROC / "kmv_storage.parquet"
    k = (
        pd.read_parquet(kmv, columns=["crop", "district", "arrivals", "date"])
        if kmv.exists()
        else pd.DataFrame()
    )
    s1 = pd.read_parquet(
        PROC / "arrivals_storage_s1.parquet", columns=["commodity", "district", "arrivals_tonnes"]
    )
    from maaru.data.crops import storage_crop_aliases

    s1["crop"] = s1["commodity"].astype(str).str.strip().str.lower().map(storage_crop_aliases())
    for c in storage_crops():
        key = c["key"]
        src = "KMV 2002-2014"
        g = k[(k["crop"] == key) & (k["date"] <= pre_test_end)] if not k.empty else k
        if g.empty or g["arrivals"].sum() <= 0:
            g = s1[s1["crop"] == key].rename(columns={"arrivals_tonnes": "arrivals"})
            src = "S1 2021+ (geography only)"
        if g.empty:
            continue
        w = g.assign(district=g["district"].map(canonical_district)).groupby("district")["arrivals"].sum()
        w = w[w > 0] / w[w > 0].sum()
        rows += [
            {"crop": key, "district": d, "weight": float(v), "weights_source": src} for d, v in w.items()
        ]
    return pd.DataFrame(rows)


def _season_dep(R: pd.Series, r: pd.Timestamp, m0: int, m1: int) -> float:
    """Season-to-date (or last complete) rain vs the trailing NORMAL_YEARS mean for the same calendar span."""
    y = r.year
    start = pd.Timestamp(y, m0, 1)
    end = pd.Timestamp(y, m1, 1) + pd.offsets.MonthEnd(0)
    if r < start:  # season not started this year -> last year's full season
        y -= 1
        start, end, upto = pd.Timestamp(y, m0, 1), pd.Timestamp(y, m1, 1) + pd.offsets.MonthEnd(0), None
    else:
        upto = min(r, end)
    stop = upto or end
    cur = R.loc[start:stop].sum()
    past = []
    for yy in range(y - NORMAL_YEARS, y):
        s0 = pd.Timestamp(yy, m0, 1)
        s1 = stop.replace(year=yy) if not (stop.month == 2 and stop.day == 29) else pd.Timestamp(yy, 2, 28)
        seg = R.loc[s0:s1]
        if len(seg) > 0.9 * (s1 - s0).days:
            past.append(seg.sum())
    if len(past) < NORMAL_YEARS // 2 or np.mean(past) <= 0:
        return np.nan
    return float(cur / np.mean(past) - 1)


def _window_dep(R: pd.Series, r: pd.Timestamp, lag0: int, lag1: int) -> float:
    a, b = r - pd.Timedelta(days=lag1), r - pd.Timedelta(days=lag0)
    cur = R.loc[a:b].sum()
    past = [
        R.loc[a - pd.DateOffset(years=k) : b - pd.DateOffset(years=k)].sum()
        for k in range(1, NORMAL_YEARS + 1)
    ]
    past = [p for p in past if p > 0]
    return float(cur / np.mean(past) - 1) if len(past) >= NORMAL_YEARS // 2 else np.nan


def rain_features(issues: pd.DataFrame, weights: pd.DataFrame) -> pd.DataFrame:
    rain = pd.read_parquet(PROC / "rain_district_daily.parquet")
    rain["district"] = rain["district"].map(canonical_district)
    piv = rain.pivot_table(index="date", columns="district", values="rain_mm", aggfunc="mean").sort_index()
    out = []
    for crop, g in issues.groupby("crop"):
        w = weights[weights["crop"] == crop].set_index("district")["weight"]
        w = w[w.index.isin(piv.columns)]
        if w.empty:
            continue
        R = (piv[w.index] * (w / w.sum())).sum(axis=1, min_count=1)
        for t in g["issue"].unique():
            r = pd.Timestamp(t) - pd.Timedelta(days=7)
            row = {
                "crop": crop,
                "issue": t,
                "sw_dep": _season_dep(R, r, 6, 9),
                "ne_dep": _season_dep(R, r, 10, 12),
            }
            if crop == "copra":
                row["rain_0_12_dep"] = _window_dep(R, r, 0, 365)
                row["rain_12_24_dep"] = _window_dep(R, r, 365, 730)
            out.append(row)
    return pd.DataFrame(out)


def water_features(issues: pd.DataFrame, weights: pd.DataFrame) -> tuple[pd.DataFrame, bool]:
    cfg = yaml.safe_load((REPO_ROOT / "config" / "reservoir_command.yaml").read_text(encoding="utf-8"))
    res = pd.read_parquet(PROC / "reservoirs_ka.parquet", columns=["reservoir", "date", "live_capacity_tmc"])
    live = res.pivot_table(index="date", columns="reservoir", values="live_capacity_tmc").sort_index()
    live = live.asfreq("D").ffill(limit=7)
    cap = live.expanding().max()  # point-in-time capacity proxy: the largest live storage seen so far
    out = []
    for crop, g in issues.groupby("crop"):
        w = weights[weights["crop"] == crop].set_index("district")["weight"]
        cw = {}
        for name, c in cfg["commands"].items():
            share = float(w.reindex(c["districts"]).fillna(0).sum())
            if share > 0:
                cw[name] = share
        if sum(cw.values()) < 0.2:  # crop not mainly grown in these command areas
            continue
        frac = None
        for name, share in cw.items():
            rs = [r for r in cfg["commands"][name]["reservoirs"] if r in live.columns]
            if not rs:
                continue
            f = live[rs].sum(axis=1, min_count=len(rs)) / cap[rs].sum(axis=1, min_count=len(rs))
            frac = f * share if frac is None else frac.add(f * share, fill_value=np.nan)
        if frac is None:
            continue
        frac = frac / sum(cw.values())
        for t in g["issue"].unique():
            r = pd.Timestamp(t) - pd.Timedelta(days=7)
            v = frac.asof(r) if r >= frac.index[0] else np.nan
            same = [
                frac.asof(r - pd.DateOffset(years=k))
                for k in range(1, WATER_ANOM_YEARS + 1)
                if r - pd.DateOffset(years=k) >= frac.index[0]
            ]
            sow = [
                pd.Timestamp(f"{y}-{md}") for y in (r.year - 1, r.year) for md in cfg["sowing_decision_dates"]
            ]
            last_sow = max([d for d in sow if d <= r], default=None)
            out.append(
                {
                    "crop": crop,
                    "issue": t,
                    "water_frac": v,
                    "water_anom": v - np.nanmedian(same) if np.isfinite(same).sum() >= 5 else np.nan,
                    "water_sowing": frac.asof(last_sow) if last_sow is not None else np.nan,
                }
            )
    return pd.DataFrame(out), bool(cfg.get("checked") or cfg.get("human_checked"))


def msp_features(rows: pd.DataFrame) -> pd.DataFrame:
    msp = pd.read_parquet(PROC / "msp.parquet").dropna(subset=["msp_inr_per_q"])
    primary = {c["key"]: c["cacp_msp_names"][0] for c in storage_crops() if c.get("cacp_msp_names")}
    msp = msp[msp.apply(lambda r: primary.get(r["crop"]) == r["cacp_name"], axis=1)]
    out = []
    for (crop, t), base in rows.groupby(["crop", "issue"])["base_log"].first().items():
        m = msp[(msp["crop"] == crop) & (msp["available_at"] <= t)].sort_values("crop_year")
        if len(m) == 0:
            continue
        latest = m.iloc[-1]["msp_inr_per_q"]
        prev = m.iloc[-2]["msp_inr_per_q"] if len(m) > 1 else np.nan
        out.append(
            {
                "crop": crop,
                "issue": t,
                "msp_gap": float(base - np.log(latest)),
                "msp_yoy": float(np.log(latest / prev)) if prev == prev else np.nan,
            }
        )
    return pd.DataFrame(out)


def _arr_anom(W: pd.Series, end: pd.Timestamp, weeks: int) -> float:
    """log(arrivals over the `weeks` ISO weeks ending `end`) minus log(median of the same weeks in each of the
    previous ARR_NORM_YEARS years). Needs >= 3 past years with arrivals in every week of the span."""

    def span(e: pd.Timestamp) -> float:
        s = W.loc[e - pd.Timedelta(weeks=weeks - 1) : e]
        return float(s.sum()) if len(s) == weeks and (s > 0).all() else np.nan

    cur = span(end)
    past = [span(end - pd.Timedelta(weeks=52 * k)) for k in range(1, ARR_NORM_YEARS + 1)]
    past = [v for v in past if np.isfinite(v)]
    if not np.isfinite(cur) or len(past) < 3:
        return np.nan
    return float(np.log(cur) - np.log(np.median(past)))


def arrivals_features(issues: pd.DataFrame, path=None) -> pd.DataFrame:
    """Karnataka state arrivals (S22 CEDA, Agmarknet quantities; trade date + 1 day). Weekly sums over ISO
    weeks
    Mon-Sun; at issue Monday t the last complete week ends Sunday t-1, whose last day is available on t."""
    path = path or PROC / "ceda_storage.parquet"
    if not path.exists():
        return pd.DataFrame()
    q = pd.read_parquet(path, columns=["crop", "indicator", "date", "quantity", "available_at"])
    q = q[(q["indicator"] == "quantities") & q["quantity"].notna()]
    out = []
    for crop, g in issues.groupby("crop"):
        d = q[q["crop"] == crop]
        if d.empty:
            continue
        daily = d.groupby("date")["quantity"].sum()
        W = daily.resample("W-SUN").sum(min_count=1)  # label = the Sunday that ends the ISO week
        for t in g["issue"].unique():
            end = pd.Timestamp(t) - pd.Timedelta(days=1)  # Sunday t-1
            avail = d.loc[d["date"] <= end, "available_at"].max()
            if pd.isna(avail) or avail > pd.Timestamp(t):
                raise AssertionError("arrivals row not available at issue")  # cannot happen; guards edits
            Wt = W.loc[:end]
            out.append(
                {
                    "crop": crop,
                    "issue": t,
                    "arr_4w_anom": _arr_anom(Wt, end, 4),
                    "arr_26w_anom": _arr_anom(Wt, end, 26),
                }
            )
    return pd.DataFrame(out)


KMV_ARRIVALS = ["arr_kmv_4w", "arr_kmv_season"]
MONOTONE.update({"arr_kmv_4w": -1, "arr_kmv_season": -1})


def kmv_arrivals_features(issues: pd.DataFrame, panel_path=None) -> pd.DataFrame:
    """Protocol v3 V2 family: Karnataka arrivals summed over KMV markets (S21, trade date + 1 day).
    arr_kmv_4w: last 4 ISO weeks (ending Sunday t-1) vs the same weeks in the previous 5 years (>= 3 years).
    arr_kmv_season: season-to-date since the last 1 June (weeks ending <= t-1) vs the same span in earlier
    years."""
    from maaru.holdsell import PANEL

    path = panel_path or PANEL
    if not path.exists():
        return pd.DataFrame()
    wk = pd.read_parquet(path, columns=["crop", "week", "arrivals"])
    out = []
    for crop, g in issues.groupby("crop"):
        a = wk[wk["crop"] == crop]
        if a.empty:
            continue
        # weekly label = Monday the week starts; the week ends Sunday = label + 6 days
        W = a.groupby("week")["arrivals"].sum().asfreq("W-MON")
        W.index = W.index + pd.Timedelta(days=6)  # relabel by the Sunday that ends the week
        for t in g["issue"].unique():
            end = pd.Timestamp(t) - pd.Timedelta(days=1)
            Wt = W.loc[:end]
            june = pd.Timestamp(end.year if end.month >= 6 else end.year - 1, 6, 1)
            n_season = max(1, int((end - june).days // 7))
            out.append(
                {
                    "crop": crop,
                    "issue": t,
                    "arr_kmv_4w": _arr_anom(Wt, end, 4),
                    "arr_kmv_season": _arr_anom(Wt, end, n_season),
                }
            )
    return pd.DataFrame(out)
