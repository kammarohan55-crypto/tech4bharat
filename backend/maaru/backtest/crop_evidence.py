"""Development-period price evidence and route break-even values for crops without verified route costs."""

from __future__ import annotations

import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from maaru.backtest.baselines import COVERAGE_GLOB, DIST, PRICES
from maaru.backtest.provenance import dev_period, write_provenance
from maaru.config import REPO_ROOT, get_assumption

CROPS = ("Onion", "Potato", "Beans")
SERIES = ["district", "market", "variety", "grade"]


def previous_report_errors(frame, start, end, lookback):
    """Evaluate persistence per exact series; tolerate reporting gaps up to the declared lookback."""
    daily = frame[frame.date <= end].sort_values("date").copy()
    if daily.duplicated([*SERIES, "date"]).any():
        raise ValueError("Multiple modal prices for an exact market/variety/grade/day")
    groups = daily.groupby(SERIES, observed=True)
    daily["source_date"] = groups.date.shift()
    daily["forecast"] = groups.modal_price.shift()
    # Restrict the universe to series seen before the test period.
    before = groups.date.transform("min") < start
    age = (daily.date - daily.source_date).dt.days
    opportunities = daily[before & (daily.date >= start)]
    paired = opportunities[age.loc[opportunities.index].between(1, lookback)].copy()
    err = (paired.modal_price - paired.forecast).abs()
    return {
        "reported_days_across_series": len(opportunities),
        "paired": len(paired),
        "series_scored": len(paired[SERIES].drop_duplicates()),
        "mae_inr_q": round(float(err.mean()), 2) if len(err) else None,
        "median_abs_error_inr_q": round(float(err.median()), 2) if len(err) else None,
        "wape_pct": round(100 * float(err.sum() / paired.modal_price.sum()), 2) if len(err) else None,
    }


def route_thresholds(frame, routes, start, end, lookback, max_km, n_villages):
    """A gross-price board elects a destination. Difference vs same-day home covers extra costs.

    A missing chosen-market price triggers the next home reporting day per D12. The threshold on such
    a trip must cover the wasted round trip and other incremental costs. No route costs are imputed.
    """
    reach = routes[routes.road_km <= max_km].sort_values(["village_id", "road_km", "mandi"])
    counts = reach.groupby("village_id").mandi.nunique()
    summary = {
        "eligible_mandis_with_cached_routes": sorted(routes.mandi.unique()),
        "villages_no_reachable_market": n_villages - len(counts),
        "villages_one_reachable_market": int((counts == 1).sum()),
        "villages_multiple_reachable_markets": int((counts > 1).sum()),
        "net_gain_inr_q": None,
    }
    if not (counts > 1).any():
        return summary
    # Use a single comparable variety/grade chosen by pre-test row count on the routed markets.
    # Require pre-test reporting at each market, and use lexical order to break count ties.
    locations = reach[reach.village_id.isin(counts[counts > 1].index)]
    routed = frame[frame.market.isin(locations.mandi.unique()) & (frame.date <= end)]
    pre = routed[routed.date < start]
    rank = pre.groupby(["variety", "grade"], observed=True).market.agg(["size", "nunique"])
    common = (
        rank[rank["nunique"] == locations.mandi.nunique()]
        .sort_index()
        .sort_values("size", ascending=False, kind="stable")
    )
    if common.empty:
        return {**summary, "reason": "No shared variety/grade before the test period"}
    variety, grade = common.index[0]
    series = routed[(routed.variety == variety) & (routed.grade == grade)]
    prices = series.pivot(index="date", columns="market", values="modal_price").sort_index()
    calendar = pd.date_range(start - pd.Timedelta(days=lookback), end)
    prices = prices.reindex(calendar)
    board = prices.ffill(limit=lookback - 1).shift() if lookback > 1 else prices.shift()
    fallback = prices.bfill().shift(-1)
    attempts, failed, unresolved, home_sales = [], 0, 0, 0
    # Villages with the same nearest-first market order have identical decisions; retain their weights.
    orders = Counter(tuple(g.mandi) for _, g in locations.groupby("village_id"))
    by_home = Counter()
    decision_days = set()
    for order, weight in orders.items():
        home = order[0]
        by_home[home] += weight
        test_home = prices.loc[start:end, home].dropna()
        decision_days.update(test_home.index)
        for day, actual_home in test_home.items():
            latest = board.loc[day, list(order)].dropna()
            # If the home price is unavailable there is no supported comparison. Stay at home.
            pick = latest.idxmax() if home in latest.index else home
            if pick == home:
                home_sales += weight
                continue
            price = prices.at[day, pick]
            if pd.isna(price):
                failed += weight
                price = fallback.at[day, home]
            if pd.isna(price):
                unresolved += weight
            else:
                attempts.extend([float(price - actual_home)] * weight)
    diffs = pd.Series(attempts, dtype=float)
    return {
        **summary,
        "variety": variety,
        "grade": grade,
        "villages_by_home_market": dict(by_home),
        "first_decision": min(decision_days).date().isoformat() if decision_days else None,
        "last_decision": max(decision_days).date().isoformat() if decision_days else None,
        "distinct_decision_days": len(decision_days),
        "home_decisions": home_sales,
        "switch_attempts": len(attempts) + unresolved,
        "failed_trips": failed,
        "unresolved_at_period_end": unresolved,
        "mean_break_even_extra_cost_per_scored_switch_inr_q": round(float(diffs.mean()), 2)
        if len(diffs)
        else None,
        "median_break_even_extra_cost_per_scored_switch_inr_q": round(float(diffs.median()), 2)
        if len(diffs)
        else None,
        "positive_gross_difference_switches": int((diffs > 0).sum()),
    }


def run():
    _, start_text, end_text = dev_period()
    start, end = pd.Timestamp(start_text), pd.Timestamp(end_text)
    lookback = int(get_assumption("live_prices.lookback_days").value)
    max_km = float(get_assumption("decision_policy.max_km_to_consider").value)
    cov_path = sorted((REPO_ROOT / "reports/data").glob(COVERAGE_GLOB))[-1]
    coverage = pd.read_csv(cov_path)
    prices = pd.read_parquet(PRICES, columns=["commodity", "date", *SERIES, "modal_price"])
    routes = pd.read_parquet(DIST)
    by_crop = {}
    for crop in CROPS:
        qualified = coverage[(coverage.commodity == crop) & coverage.eligible][["district", "market"]]
        frame = prices[prices.commodity == crop].merge(qualified, validate="many_to_one")
        travel = routes[routes.mandi.isin(qualified.market)]
        by_crop[crop] = {
            "eligible_markets": len(qualified),
            "price_baseline": previous_report_errors(frame, start, end, lookback),
            "routes": route_thresholds(
                frame, travel, start, end, lookback, max_km, routes.village_id.nunique()
            ),
        }
    out = REPO_ROOT / "reports/backtest" / (datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "_crop_evidence")
    out.mkdir(parents=True, exist_ok=False)
    conf = {
        "start": start_text,
        "end": end_text,
        "lookback_days": lookback,
        "radius_km": max_km,
        "forecast": "latest previous modal price for the same district, market, variety and grade",
        "route_policy": "highest previous gross price among reachable eligible markets; ties prefer nearer",
        "weight": "one decision per village and observed home reporting day; repeated routes are dependent",
    }
    (out / "summary.json").write_text(
        json.dumps({"settings": conf, "crops": by_crop}, indent=2, allow_nan=False), "utf-8"
    )
    write_provenance(out, conf, [PRICES, DIST, cov_path, Path(__file__).resolve()])
    return out
