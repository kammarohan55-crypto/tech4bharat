"""Forecaster leakage guards + arrival unit conversion. Prices here are TEST FIXTURES."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from maaru.costs.units import to_tonnes
from maaru.forecast.quantile import build_rows


def test_to_tonnes_known_units_only():
    assert to_tonnes(5, "Tonnes") == 5
    assert to_tonnes(20, "Quintal") == pytest.approx(2.0)
    assert to_tonnes(500, "kg") == pytest.approx(0.5)
    assert to_tonnes(3, "Bags") is None  # unknown unit: never guessed


def fixture_prices():
    idx = pd.date_range("2024-01-01", periods=60, freq="D")
    rng = np.random.default_rng(0)
    return pd.DataFrame(
        {
            "FixtureA": 1000 + rng.normal(0, 50, 60).cumsum(),
            "FixtureB": 1200 + rng.normal(0, 50, 60).cumsum(),
        },
        index=idx,
    )


def test_rows_targets_are_strictly_after_as_of_and_features_ignore_the_future():
    p = fixture_prices()
    rows = build_rows(p, (1, 2, 3), "2024-01-10", "2024-02-29")
    assert (rows["target_date"] > rows["as_of"]).all()
    # Changing prices AFTER a given as_of must not change that row's features.
    cut = pd.Timestamp("2024-02-01")
    p2 = p.copy()
    p2.loc[p2.index > cut] = 99999.0
    rows2 = build_rows(p2, (1,), "2024-01-10", "2024-02-29")
    a = rows[(rows["as_of"] == cut) & (rows["horizon"] == 1)].sort_values("market")
    b = rows2[(rows2["as_of"] == cut) & (rows2["horizon"] == 1)].sort_values("market")
    feats = ["last", "ret1", "ret7", "mean7", "std28", "cluster_med", "spread"]
    pd.testing.assert_frame_equal(a[feats].reset_index(drop=True), b[feats].reset_index(drop=True))


def test_target_is_change_from_last_known_price():
    rows = build_rows(fixture_prices(), (1,), "2024-01-10", "2024-02-29")
    assert np.allclose(rows["target_ret"], np.log(rows["target"] / rows["last"]))


def test_rows_exist_even_when_the_target_day_has_no_report():
    """D55: forecasts must not be conditioned on whether the future price exists."""
    p = fixture_prices()
    p.loc[pd.Timestamp("2024-02-10"), "FixtureA"] = np.nan  # FixtureA does not report on Feb 10
    rows = build_rows(p, (1,), "2024-01-10", "2024-02-29")
    r = rows[(rows["market"] == "FixtureA") & (rows["target_date"] == pd.Timestamp("2024-02-10"))]
    assert len(r) == 1 and np.isnan(r["target"].iloc[0])  # the row is still there to be forecast
