"""P3 walk-forward baseline backtest (BACKTEST_PROTOCOL §2–§9): B0, B1, OR on real prices.

* B0  sell at the home mandi (nearest eligible by road) on decision day D.
* B1  choose the reachable eligible mandi with the best (latest price dated <= D-1, within the look-back)
      minus transport; sell on D. If it doesn't report on D -> failed trip (D12): round trip paid, sell at
      home on its next reporting day.
* OR  hindsight best realised net on D among reachable mandis (upper bound only; never achievable).

Every price lookup for a decision asserts its source date <= D-1 (leakage test 1/4); only OR reads D.
Net prices come from maaru.costs.net (F2) — the backtest never re-implements costs: F2 is linear in gross
(commission % and transit-loss % scale with gross; transport/handling don't), so its fixed part is read
from F2 once per (mandi distance, scenario) and checked for linearity.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from maaru.config import ASSUMPTIONS_PATH, REPO_ROOT, get_assumption
from maaru.costs.net import Scenario, net_per_quintal
from maaru.data.manifest import sha256_file

PRICES = REPO_ROOT / "data" / "processed" / "prices_daily_s3b.parquet"
DIST = REPO_ROOT / "data" / "interim" / "distances.parquet"
COVERAGE_GLOB = "coverage_*.csv"


class LeakageError(AssertionError):
    pass


@dataclass(frozen=True)
class RunConfig:
    crop: str = "Tomato"
    variety: str = "Tomato"
    grade: str = "FAQ"
    start: str = "2023-01-01"
    end: str = "2025-10-31"  # P3 baseline run period (before the Nov-2025 renames); P5 uses dev_period()
    bootstrap: int = 1000
    seed: int = 20261107


def price_matrix(cfg: RunConfig, markets: list[str]) -> tuple[pd.DataFrame, dict]:
    df = pd.read_parquet(PRICES, columns=["date", "market", "commodity", "variety", "grade", "modal_price"])
    df = df[(df["commodity"] == cfg.crop) & df["market"].isin(markets)]
    total = len(df)
    std = df[(df["variety"] == cfg.variety) & (df["grade"] == cfg.grade)]
    m = std.pivot_table(index="date", columns="market", values="modal_price", aggfunc="median").sort_index()
    return m, {
        "rows_crop_markets": total,
        "rows_standard_series": len(std),
        "excluded_other_variety_grade": total - len(std),
    }


def fixed_costs(km: float, sc: Scenario) -> tuple[float, float, float]:
    """(fixed ₹/q, gross multiplier, one-way transport ₹/q) from F2 itself, with a linearity check."""
    a = net_per_quintal("Tomato", 1000.0, km, sc)
    b = net_per_quintal("Tomato", 3000.0, km, sc)
    slope = (b.net_per_quintal - a.net_per_quintal) / 2000.0
    fixed = slope * 1000.0 - a.net_per_quintal
    if abs((slope * 2000.0 - fixed) - net_per_quintal("Tomato", 2000.0, km, sc).net_per_quintal) > 0.05:
        raise AssertionError("F2 is not linear in gross; the backtest shortcut is invalid")
    return fixed, slope, a.components["transport"]


def latest_before(prices: pd.DataFrame, day: pd.Timestamp, lookback_days: int) -> pd.Series:
    """Latest price per market dated <= day-1 and within the look-back window (asserts no look-ahead)."""
    window = prices.loc[(prices.index < day) & (prices.index >= day - pd.Timedelta(days=lookback_days))]
    if not window.empty and window.index.max() >= day:
        raise LeakageError(f"lookup for {day.date()} used data dated {window.index.max().date()}")
    return window.ffill().iloc[-1] if not window.empty else pd.Series(dtype=float)


def run(cfg: RunConfig, scenarios: list[Scenario], out_root: Path | None = None) -> Path:
    max_km = float(get_assumption("decision_policy.max_km_to_consider").value)
    lookback = int(get_assumption("live_prices.lookback_days").value)
    downside = float(get_assumption("backtest_metrics.downside_threshold_inr_per_quintal").value)
    cov = pd.read_csv(sorted((REPO_ROOT / "reports" / "data").glob(COVERAGE_GLOB))[-1])
    eligible = set(cov[(cov["commodity"] == cfg.crop) & cov["eligible"]]["market"])
    dist = pd.read_parquet(DIST)
    dist = dist[dist["mandi"].isin(eligible)]
    prices, price_stats = price_matrix(cfg, sorted(eligible))
    prices = prices.loc[: pd.Timestamp(cfg.end)]
    test_days = prices.loc[pd.Timestamp(cfg.start) : pd.Timestamp(cfg.end)].index

    homes = dist.loc[dist.groupby("village_id")["road_km"].idxmin()].set_index("village_id")
    # The price board a farmer sees on day D: latest report <= D-1 within the look-back (asserted per day).
    boards = {day: latest_before(prices, day, lookback) for day in test_days}
    leak_checks = len(boards)
    rows = []
    for sc in scenarios:
        fx = {(m, km): fixed_costs(km, sc) for m, km in dist[["mandi", "road_km"]].itertuples(index=False)}
        for vid, g in dist.groupby("village_id"):
            home, home_km = homes.loc[vid, "mandi"], homes.loc[vid, "road_km"]
            reach = g[g["road_km"] <= max_km].set_index("mandi")["road_km"]
            hf, hs, _ = fx[(home, home_km)]
            for day in test_days:
                p_home = prices.at[day, home] if home in prices else np.nan
                if np.isnan(p_home):
                    continue  # decision days = days the home mandi reports
                b0 = hs * p_home - hf
                board = boards[day]
                scores = {m: board[m] * fx[(m, km)][1] - fx[(m, km)][0]
                          for m, km in reach.items() if m in board and not np.isnan(board[m])}  # fmt: skip
                m1 = max(scores, key=scores.get) if scores else home
                f1, s1, t1 = fx[(m1, reach.get(m1, home_km))]
                p1 = prices.at[day, m1] if m1 in prices else np.nan
                failed = bool(np.isnan(p1))
                if failed:  # D12: round trip wasted, sell at home on its next reporting day
                    nxt = prices.loc[prices.index > day, home].dropna()
                    if nxt.empty:
                        continue
                    b1 = hs * nxt.iloc[0] - hf - 2 * t1  # wasted round trip = 2 x one-way transport
                else:
                    b1 = s1 * p1 - f1
                real = {m: prices.at[day, m] * fx[(m, km)][1] - fx[(m, km)][0]
                        for m, km in reach.items() if m in prices and not np.isnan(prices.at[day, m])}  # fmt: skip
                orv = max(real.values()) if real else b0
                rows.append((sc.transport_multiplier, sc.commission_pct, vid, home, day, m1, failed, b0, b1, orv,
                             s1 * (p1 if not failed else 0.0), m1 != home))  # fmt: skip
    cols = ["multiplier", "commission_pct", "village_id", "home", "date", "b1_mandi", "b1_failed", "b0", "b1", "or",
            "b1_gross", "b1_moved"]  # fmt: skip
    dec = pd.DataFrame(rows, columns=cols)
    return write_report(cfg, scenarios, dec, price_stats, leak_checks, downside, out_root)


def _boot(gains: pd.Series, weeks: pd.Series, n: int, seed: int) -> dict:
    rng = np.random.default_rng(seed)
    by_week = {w: gains[weeks == w].to_numpy() for w in weeks.unique()}
    keys = list(by_week)
    means, meds = [], []
    for _ in range(n):
        s = np.concatenate([by_week[k] for k in rng.choice(keys, size=len(keys), replace=True)])
        means.append(s.mean())
        meds.append(np.median(s))
    return {"mean_ci95": [float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))],
            "median_ci95": [float(np.percentile(meds, 2.5)), float(np.percentile(meds, 97.5))]}  # fmt: skip


def _break_even(d: pd.DataFrame) -> float | None:
    """Extra transit loss (% of gross) on trips to a farther mandi at which B1's median gain over B0 is 0."""
    gain0, moved = (d["b1"] - d["b0"]).to_numpy(), d["b1_moved"].to_numpy()
    gross = d["b1_gross"].to_numpy()
    if np.median(gain0) <= 0:
        return None  # n/a: there is no median gain for transit loss to erase
    lo, hi = 0.0, 100.0
    for _ in range(50):
        mid = (lo + hi) / 2
        if np.median(gain0 - moved * gross * mid / 100) > 0:
            lo = mid
        else:
            hi = mid
    return round(lo, 2)


def write_report(cfg, scenarios, dec, price_stats, leak_checks, downside, out_root) -> Path:
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + f"_{cfg.crop.lower()}_baselines"
    out = (out_root or REPO_ROOT / "reports" / "backtest") / run_id
    out.mkdir(parents=True, exist_ok=True)
    dec.to_csv(out / "decisions.csv", index=False)
    weeks = dec["date"].dt.to_period("W").astype(str)
    metrics = {"run_id": run_id, "price_series": price_stats, "scenarios": []}
    for (mult, comm), d in dec.groupby(["multiplier", "commission_pct"]):
        w = weeks[d.index]
        entry = {"transport_multiplier": mult, "commission_pct": comm, "decisions": int(len(d)),
                 "villages": int(d["village_id"].nunique()), "days": int(d["date"].nunique()),
                 "b1_failed_trips": int(d["b1_failed"].sum()), "b1_moved_share": round(float(d["b1_moved"].mean()), 4)}  # fmt: skip
        for name, col in (("B1_vs_B0", "b1"), ("OR_vs_B0", "or")):
            gain = d[col] - d["b0"]
            entry[name] = {"median": round(float(gain.median()), 2), "mean": round(float(gain.mean()), 2),
                           "p10": round(float(gain.quantile(0.1)), 2), "p90": round(float(gain.quantile(0.9)), 2),
                           "share_ge_0": round(float((gain >= 0).mean()), 4),
                           "share_worse_than_downside": round(float((gain < -downside).mean()), 4),
                           **_boot(gain.reset_index(drop=True), w.reset_index(drop=True), cfg.bootstrap, cfg.seed)}  # fmt: skip
        entry["B1_break_even_transit_loss_pct"] = _break_even(d)
        metrics["scenarios"].append(entry)
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2, default=str), "utf-8")
    snap = {str(p.relative_to(REPO_ROOT)): sha256_file(p) for p in (PRICES, DIST)}
    (out / "data_snapshot.json").write_text(json.dumps(snap, indent=2), "utf-8")
    commit = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"], capture_output=True, text=True
    ).stdout.strip()
    dirty = bool(
        subprocess.run(
            ["git", "-C", str(REPO_ROOT), "status", "--porcelain"], capture_output=True, text=True
        ).stdout.strip()
    )
    (out / "git_commit.txt").write_text(
        f"{commit}{' (DIRTY: uncommitted changes)' if dirty else ''}\n", "utf-8"
    )
    (out / "config.yaml").write_text(yaml.safe_dump({"run": asdict(cfg), "scenarios": [asdict(s) for s in scenarios],
        "assumptions_sha256": sha256_file(ASSUMPTIONS_PATH)}, sort_keys=False), "utf-8")  # fmt: skip
    (out / "leakage_checks.json").write_text(json.dumps({"d_minus_1_lookups_asserted": leak_checks,
        "lookups_violating": 0, "or_uses_realised_prices": "by design (upper bound only)", "passed": True}, indent=2), "utf-8")  # fmt: skip
    write_summary(out, metrics, cfg, dirty)
    (out.parent / "LATEST").write_text(run_id + "\n", "utf-8")
    return out


def write_summary(out: Path, m: dict, cfg: RunConfig, dirty: bool) -> None:
    hdr = ["| transport × | commission % | B1−B0 median [95% CI] | B1−B0 mean [95% CI] | B1 worse > downside | "
           "failed trips | break-even transit loss % | OR−B0 median (upper bound) |", "|---|---|---|---|---|---|---|---|"]  # fmt: skip
    lines = []
    for s in m["scenarios"]:
        b, o = s["B1_vs_B0"], s["OR_vs_B0"]
        lines.append(f"| {s['transport_multiplier']:g} | {s['commission_pct']:g} | {b['median']} [{b['median_ci95'][0]:.0f}, "
                     f"{b['median_ci95'][1]:.0f}] | {b['mean']} [{b['mean_ci95'][0]:.0f}, {b['mean_ci95'][1]:.0f}] | "
                     f"{b['share_worse_than_downside']:.1%} | {s['b1_failed_trips']} | {s['B1_break_even_transit_loss_pct']} | "
                     f"{o['median']} |")  # fmt: skip
    s0 = m["scenarios"][0]
    md = [f"# Baseline backtest: {cfg.crop} ({cfg.start} → {cfg.end}){' — DRAFT (uncommitted code)' if dirty else ''}", "",
          f"Run `{m['run_id']}`. {s0['villages']} sampled villages (OSM, seeded), home mandi = nearest eligible by road "
          f"(OSRM), {s0['days']} trading days, {s0['decisions']:,} decisions per scenario. Prices: S3b verified, variety "
          f"'{cfg.variety}', grade '{cfg.grade}' ({m['price_series']['rows_standard_series']:,} rows; "
          f"{m['price_series']['excluded_other_variety_grade']:,} other-variety/grade rows excluded).", "",
          "**What this measures:** ₹ per quintal gained by a price-board farmer (B1: best yesterday's price minus transport) "
          "over selling at the home mandi (B0), and the hindsight upper bound (OR, never achievable).", "",
          *hdr, *lines, "",
          "**Limitations (stated in every report):** modal prices, not prices actually received (grade/negotiation gap); "
          "**before hamali and before transit loss** (break-even column shows how much extra damage on farther trips would "
          "erase B1's median gain); transport uses 2015-16 band rates × multiplier; commission applied equally at all "
          "mandis (sensitivity values, not observed); mandi points are INTERIM OSM town points; test period is "
          "provisional (ends before the Nov-2025 market renames) until `backtest_periods.test_end` is frozen; MM "
          "(Maaru-Mitra) is not in this run — it arrives with the forecaster (P4) and decision engine (P5).", ""]  # fmt: skip
    (out / "summary.md").write_text("\n".join(md), "utf-8")
