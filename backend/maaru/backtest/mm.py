"""P5 headline backtest: Maaru-Mitra (MM) vs B0 (home today) vs B1 (price board), on real prices.

MM (F5): options = reachable eligible mandis that are *dynamically reliable* (traded on >= min_reporting_rate
of the same weekday in the last reporting_lookback_weeks, using data <= D-1) x sell-day offsets (tomato 0/1).
Each option's net P10/P50/P90 = F2 applied to the out-of-sample forecast quantiles (walk-forward run in
reports/forecast/LATEST). Risk rule: highest net P50 subject to net P10 >= net P50(home, today) - tolerance;
if nothing qualifies, sell at home today. Realised net uses the actual modal price on the chosen day; a
missing report = failed trip (round trip paid, sell at home on its next reporting day).
Evaluated on the development period only; the lockbox (D50) is untouched.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from maaru.backtest.baselines import DIST, PRICES, RunConfig, _boot, fixed_costs, latest_before, price_matrix
from maaru.backtest.provenance import dev_period, write_provenance
from maaru.config import REPO_ROOT, get_assumption
from maaru.costs.net import Scenario


def reliability(prices: pd.DataFrame, day: pd.Timestamp, weeks: int) -> pd.Series:
    """Share of the last `weeks` same-weekday dates (all < day) on which each market reported."""
    dates = [day - pd.Timedelta(weeks=k) for k in range(1, weeks + 1)]
    sub = prices.reindex(dates)
    assert max(dates) < day
    return sub.notna().mean()


def run(scenarios: list[tuple[Scenario, float]], start: str | None = None, end: str | None = None) -> Path:
    rc = RunConfig()
    _, d_start, d_end = dev_period()
    start, end = start or d_start, end or d_end
    fc_dir = (
        REPO_ROOT
        / "reports"
        / "forecast"
        / (REPO_ROOT / "reports" / "forecast" / "LATEST").read_text().strip()
    )
    preds = pd.read_csv(fc_dir / "predictions.csv", parse_dates=["as_of", "target_date"])
    max_km = float(get_assumption("decision_policy.max_km_to_consider").value)
    min_rel = float(get_assumption("decision_policy.min_reporting_rate").value)
    weeks = int(get_assumption("decision_policy.reporting_lookback_weeks").value)
    offsets = get_assumption("decision_policy.tomato_sell_day_offsets").value
    lookback = int(get_assumption("live_prices.lookback_days").value)
    downside = float(get_assumption("backtest_metrics.downside_threshold_inr_per_quintal").value)

    cov = pd.read_csv(sorted((REPO_ROOT / "reports" / "data").glob("coverage_*.csv"))[-1])
    eligible = sorted(set(cov[(cov["commodity"] == rc.crop) & cov["eligible"]]["market"]))
    dist = pd.read_parquet(DIST)
    dist = dist[dist["mandi"].isin(eligible)]
    prices, _ = price_matrix(rc, eligible)
    markets = [m for m in eligible if m in prices.columns]
    villages = sorted(dist["village_id"].unique())
    km = dist.pivot_table(index="village_id", columns="mandi", values="road_km").reindex(
        index=villages, columns=markets
    )
    home_idx = np.nanargmin(km.to_numpy(), axis=1)
    reach = km.to_numpy() <= max_km
    P = prices.reindex(columns=markets)
    days = P.loc[pd.Timestamp(start) : pd.Timestamp(end)].index
    q = {(r.market, r.as_of, int(r.horizon)): (r.p10, r.p50, r.p90) for r in preds.itertuples()}

    rows = []
    for sc, tol in scenarios:
        F = np.zeros((len(villages), len(markets)))
        S = np.zeros_like(F)
        T = np.zeros_like(F)
        for i, _v in enumerate(villages):
            for j, _m in enumerate(markets):
                F[i, j], S[i, j], T[i, j] = (
                    fixed_costs(float(km.iat[i, j]), sc) if not np.isnan(km.iat[i, j]) else (np.nan,) * 3
                )
        for day in days:
            as_of = day - pd.Timedelta(days=1)
            p_today = P.loc[day].to_numpy()
            board = latest_before(P, day, lookback).reindex(markets).to_numpy()
            rel = reliability(P, day, weeks).reindex(markets).to_numpy() >= min_rel
            # forecast quantiles per (offset, market): shape (O, M, 3); NaN if no forecast
            Q = np.full((len(offsets), len(markets), 3), np.nan)
            for o, off in enumerate(offsets):
                for j, m in enumerate(markets):
                    if (m, as_of, off + 1) in q:
                        Q[o, j] = q[(m, as_of, off + 1)]
            for i, vid in enumerate(villages):
                h = home_idx[i]
                if np.isnan(p_today[h]):
                    continue
                b0 = S[i, h] * p_today[h] - F[i, h]
                # B1: best yesterday's board minus transport among reachable eligible markets
                sc_b1 = np.where(reach[i] & ~np.isnan(board), S[i] * board - F[i], -np.inf)
                j1 = int(np.argmax(sc_b1)) if np.isfinite(sc_b1).any() else h
                b1 = realised(P, day, i, j1, h, S, F, T, markets)
                # MM: options = reachable & reliable & forecast available
                net = S[i][None, :, None] * Q - F[i][None, :, None]  # (O, M, 3) net P10/P50/P90
                ok = (reach[i] & rel)[None, :] & ~np.isnan(net[:, :, 1])
                # Reference = forecast net at home today; if missing, the last known (<= D-1) home price, never the
                # realised price on D (audit fix, D60). If neither exists, MM sells at home (no option qualifies).
                home_ref = net[0, h, 1]
                if np.isnan(home_ref) and not np.isnan(board[h]):
                    home_ref = S[i, h] * board[h] - F[i, h]
                ok &= (net[:, :, 0] >= home_ref - tol) if not np.isnan(home_ref) else False
                if ok.any():
                    o_best, j_best = np.unravel_index(
                        np.argmax(np.where(ok, net[:, :, 1], -np.inf)), ok.shape
                    )
                else:
                    o_best, j_best = 0, h
                mm = realised(
                    P, day + pd.Timedelta(days=int(offsets[o_best])), i, int(j_best), h, S, F, T, markets
                )
                rows.append((sc.transport_multiplier, sc.commission_pct, tol, vid, day, markets[h], markets[j1],
                             markets[j_best], int(offsets[o_best]), b0, b1[0], b1[1], mm[0], mm[1]))  # fmt: skip
    cols = ["multiplier", "commission_pct", "risk_tolerance", "village_id", "date", "home", "b1_mandi", "mm_mandi",
            "mm_offset", "b0", "b1", "b1_failed", "mm", "mm_failed"]  # fmt: skip
    out = report(pd.DataFrame(rows, columns=cols), fc_dir.name, downside, start, end)
    write_provenance(out, {"policy": "MM vs B0 vs B1", "scenarios": [[s.transport_multiplier, s.commission_pct, t] for s, t in scenarios],
                           "requested_period": [start, end], "forecast_run": fc_dir.name},
                     [PRICES, DIST, fc_dir / "predictions.csv"])  # fmt: skip
    return out


def realised(P, day, i, j, h, S, F, T, markets) -> tuple[float, bool]:
    """Realised net for selling at market j on `day`; failed trip if it didn't report (D12)."""
    m, home = markets[j], markets[h]
    if day in P.index and not np.isnan(P.at[day, m]):
        return S[i, j] * P.at[day, m] - F[i, j], False
    nxt = P.loc[P.index > day, home].dropna()
    if nxt.empty:
        return np.nan, True
    extra = 2 * T[i, j] if j != h else 0.0
    return S[i, h] * nxt.iloc[0] - F[i, h] - extra, True


def report(d: pd.DataFrame, fc_run: str, downside: float, start: str, end: str) -> Path:
    d = d.dropna(subset=["b0", "b1", "mm"])
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "_tomato_mm"
    out = REPO_ROOT / "reports" / "backtest" / run_id
    out.mkdir(parents=True, exist_ok=True)
    d.to_csv(out / "decisions.csv", index=False)
    weeks = d["date"].dt.to_period("W").astype(str)
    actual = [str(d["date"].min().date()), str(d["date"].max().date())]
    res = {"run_id": run_id, "forecast_run": fc_run, "requested_period": [start, end], "period": actual,
           "period_note": "decision days = days the home mandi reported (B0 needs that price); the standard Tomato/FAQ series under the pre-rename market names ends here in S3b", "scenarios": []}  # fmt: skip
    for (mult, comm, tol), g in d.groupby(["multiplier", "commission_pct", "risk_tolerance"]):
        e = {"transport_multiplier": mult, "commission_pct": comm, "risk_tolerance": tol, "decisions": int(len(g)),
             "mm_failed_trips": int(g["mm_failed"].sum()), "b1_failed_trips": int(g["b1_failed"].sum()),
             "mm_moved_share": round(float((g["mm_mandi"] != g["home"]).mean()), 4),
             "mm_wait_share": round(float((g["mm_offset"] > 0).mean()), 4)}  # fmt: skip
        for name, a, b in (("MM_vs_B0", "mm", "b0"), ("MM_vs_B1", "mm", "b1"), ("B1_vs_B0", "b1", "b0")):
            gain = (g[a] - g[b]).reset_index(drop=True)
            e[name] = {"median": round(float(gain.median()), 2), "mean": round(float(gain.mean()), 2),
                       "p10": round(float(gain.quantile(0.1)), 2), "share_ge_0": round(float((gain >= 0).mean()), 4),
                       "share_worse_than_downside": round(float((gain < -downside).mean()), 4),
                       **_boot(gain, weeks[g.index].reset_index(drop=True), 1000, 20261107)}  # fmt: skip
        res["scenarios"].append(e)
    (out / "metrics.json").write_text(json.dumps(res, indent=2, default=str), "utf-8")
    (out.parent / "LATEST_MM").write_text(run_id + "\n", "utf-8")
    return out
