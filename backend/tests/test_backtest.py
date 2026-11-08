"""Backtest building blocks. Prices here are TEST FIXTURES."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from maaru.backtest.baselines import _break_even, fixed_costs, latest_before
from maaru.costs.net import Scenario, net_per_quintal


def test_board_never_contains_day_d_or_stale_prices():
    idx = pd.to_datetime(["2024-01-01", "2024-01-05", "2024-01-10", "2024-01-11"])
    prices = pd.DataFrame(
        {"FixtureA": [100.0, 200.0, 300.0, 999.0], "FixtureB": [50.0, np.nan, np.nan, np.nan]}, index=idx
    )
    board = latest_before(prices, pd.Timestamp("2024-01-11"), lookback_days=7)
    assert board["FixtureA"] == 300.0  # D-1 or earlier; the 999 on day D is never visible
    assert np.isnan(board["FixtureB"])  # its last report (Jan 1) is outside the 7-day look-back


def test_fixed_costs_reproduce_f2_exactly():
    sc = Scenario(1.5, commission_pct=5)
    fixed, slope, transport = fixed_costs(40.0, sc)
    for gross in (800.0, 2500.0):
        assert slope * gross - fixed == pytest.approx(
            net_per_quintal("Tomato", gross, 40.0, sc).net_per_quintal, abs=0.02
        )
    assert transport == net_per_quintal("Tomato", 1000.0, 40.0, sc).components["transport"]


def test_break_even_is_none_without_a_median_gain_and_positive_with_one():
    zero = pd.DataFrame(
        {
            "b1": [0.0, 0.0, 10.0],
            "b0": [0.0, 0.0, 0.0],
            "b1_moved": [False, False, True],
            "b1_gross": [0, 0, 1000.0],
        }
    )
    assert _break_even(zero) is None
    pos = pd.DataFrame({"b1": [100.0] * 3, "b0": [0.0] * 3, "b1_moved": [True] * 3, "b1_gross": [1000.0] * 3})
    assert _break_even(pos) == pytest.approx(10.0, abs=0.01)  # 10% of ₹1000 erases a ₹100 gain
