"""Protocol v3 rule (b), the seasonal rule: holds only when the B1 median gain beats costs, respects storage
limits, and is judged on the realised outcome (fixtures, no data)."""

import numpy as np
import pandas as pd
import pytest

from maaru.holdsell.decide import Costs
from maaru.holdsell.decision_v3 import seasonal_rule_backtest

C = Costs(commission=0.0, loss_per_month=0.0, rent_per_month=0.0, interest_per_month=0.0)


def _frames(b1_change, y_change):
    t = pd.Timestamp("2020-04-06")  # a first Monday
    keys = [{"crop": "onion", "issue": t, "h": h} for h in (1, 2, 4)]
    b1 = pd.DataFrame([{**k, "q0.5": np.log(1 + b1_change[k["h"]])} for k in keys])
    rows = pd.DataFrame([{**k, "y": np.log(1 + y_change[k["h"]]), "base_log": np.log(1000.0)} for k in keys])
    return b1, rows


def test_holds_to_the_best_seasonal_median_window_and_scores_the_realised_gain():
    b1, rows = _frames({1: 0.02, 2: 0.10, 4: 0.05}, {1: 0.0, 2: -0.03, 4: 0.2})
    bt = seasonal_rule_backtest(b1, rows, {"onion": C})
    r = bt.iloc[0]
    assert r["model_h"] == 2  # largest seasonal median gain
    assert r["model_gain"] == pytest.approx(-30.0)  # judged on what really happened
    assert r["seasonal_gain"] == 0.0 and r["best_possible"] == pytest.approx(200.0)


def test_sells_now_when_no_window_beats_costs_and_respects_storage_limits():
    b1, rows = _frames({1: -0.01, 2: -0.02, 4: -0.03}, {1: 0.1, 2: 0.1, 4: 0.1})
    assert seasonal_rule_backtest(b1, rows, {"onion": C}).iloc[0]["model_h"] is None

    class Rule:  # only 1-month holds allowed
        def blocks(self, h, month):
            return ["beyond_safe_storage"] if h > 1 else []

    b1, rows = _frames({1: 0.01, 2: 0.10, 4: 0.20}, {1: 0.05, 2: 0.3, 4: 0.5})
    r = seasonal_rule_backtest(b1, rows, {"onion": C}, storage={"onion": Rule()}).iloc[0]
    assert r["model_h"] == 1
    assert r["best_possible"] == pytest.approx(50.0)  # blocked windows are not "possible"
