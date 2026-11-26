"""F17 decision economics: the ChatGPT guide's worked cases reproduce exactly; decision rules hold."""

import pytest

from maaru.holdsell.decide import Costs, break_even_rent, decide, gain

ZERO = Costs(commission=0.0, loss_per_month=0.0, rent_per_month=0.0, interest_per_month=0.0)


def test_guide_case_b_reproduces_51_33():
    # Guide case B: net now 2,400; P10 2,640 x 0.99 weight x 0.98 grade - 110 later costs = 2,451.33
    c = Costs(commission=0.0, loss_per_month=1 - 0.99 * 0.98, rent_per_month=110.0, interest_per_month=0.0)
    assert gain(2640, 2400, 1, c) == pytest.approx(51.33, abs=0.01)


def test_guide_case_a_low_case_is_negative_so_no_window():
    c = Costs(commission=0.0, loss_per_month=0.02, rent_per_month=100.0, interest_per_month=0.0)
    assert gain(2445, 2400, 1, c) == pytest.approx(-103.9, abs=0.01)
    w = [{"h": 1, "days_to_window": 30, "p10": 2445, "p50": 2600, "p90": 2780}]
    out = decide(2400, w, c, slice_enabled={1: True})
    assert out["state"] == "UNCERTAIN" and out["chosen"] is None  # median positive, downside negative


def test_hold_picks_largest_p10_gain_and_ties_go_earlier():
    w = [
        {"h": 1, "days_to_window": 30, "p10": 2500, "p50": 2600, "p90": 2700},
        {"h": 3, "days_to_window": 90, "p10": 2500, "p50": 2700, "p90": 2900},
    ]
    out = decide(2400, w, ZERO, slice_enabled={1: True, 3: True})
    assert out["state"] == "HOLD" and out["chosen"]["h"] == 1  # equal P10 gain -> earlier window


def test_guards_block_hold_and_sell_now_needs_every_median_negative():
    w = [{"h": 2, "days_to_window": 60, "p10": 2500, "p50": 2600, "p90": 2700}]
    assert decide(2400, w, ZERO, slice_enabled={2: False})["state"] == "UNCERTAIN"
    assert decide(2400, w, ZERO, slice_enabled={2: True}, cash_need_days=30)["state"] == "UNCERTAIN"
    assert decide(2400, w, ZERO, slice_enabled={2: True}, guards=("policy_shock",))["state"] == "UNCERTAIN"
    low = [{"h": 2, "days_to_window": 60, "p10": 2000, "p50": 2300, "p90": 2500}]
    assert decide(2400, low, ZERO, slice_enabled={2: True})["state"] == "SELL_NOW"


def test_break_even_rent_zeroes_the_gain():
    c = Costs(commission=0.05, loss_per_month=0.01, rent_per_month=0.0, interest_per_month=0.01)
    r = break_even_rent(2700, 2400, 3, c)
    c2 = Costs(commission=0.05, loss_per_month=0.01, rent_per_month=r, interest_per_month=0.01)
    assert gain(2700, 2400, 3, c2) == pytest.approx(0.0, abs=1e-9)


def test_analog_selection_ignores_outcomes_and_future_years():
    import numpy as np
    import pandas as pd

    from maaru.holdsell import analogs

    rng = np.random.default_rng(3)
    issues = [pd.Timestamp(f"{y}-11-02") for y in range(2008, 2026)]
    feats = pd.DataFrame(
        {
            "crop": "paddy",
            "issue": issues,
            "pos52": rng.normal(size=18),
            "sw_dep": rng.normal(size=18),
            "enso": "neutral",
        }
    )
    t = pd.Timestamp("2025-11-02")
    a = analogs.find(feats, "paddy", t, drivers=["pos52", "sw_dep"])
    years = [x["year"] for x in a["analogs"]]
    assert all(y <= 2024 for y in years)  # only fully realised past years (2025's window is not over)
    tg = pd.DataFrame(
        {
            "crop": "paddy",
            "issue": issues,
            "h": 6,
            "y": rng.normal(size=18),
            "target_end": [i + pd.DateOffset(months=7) for i in issues],
        }
    )
    tg2 = tg.assign(y=-tg["y"])  # flip every outcome
    b = analogs.find(feats, "paddy", t, drivers=["pos52", "sw_dep"])
    assert [x["year"] for x in b["analogs"]] == years  # selection never looks at outcomes
    br = analogs.base_rate("paddy", t, 6, tg)
    assert br["years"] >= 1 and br["last_year"] <= 2024
    assert analogs.base_rate("paddy", t, 6, tg2)["years"] == br["years"]


def test_calibration_uses_only_matured_past_outcomes_and_fixes_coverage():
    import numpy as np
    import pandas as pd

    from maaru.holdsell import calibrate

    rng = np.random.default_rng(0)
    cut = pd.date_range("2015-01-05", periods=60, freq="MS")
    rows = []
    for c in cut:
        for _ in range(20):
            y = rng.normal(0, 0.2)
            rows.append(
                {
                    "cutoff": c,
                    "issue": c,
                    "h": 1,
                    "target_end": c + pd.Timedelta(days=60),
                    "y": y,
                    "vol13": 0.05,
                    "q0.1": -0.1,
                    "q0.25": -0.05,
                    "q0.5": 0.0,
                    "q0.75": 0.05,
                    "q0.9": 0.1,
                }
            )
    pred = pd.DataFrame(rows)
    raw_cov = ((pred["y"] >= pred["q0.1"]) & (pred["y"] <= pred["q0.9"])).mean()
    cal = calibrate.apply(pred)
    late = cal[cal["cutoff"] >= cut[40]]
    cov = ((late["y"] >= late["q0.1"]) & (late["y"] <= late["q0.9"])).mean()
    assert raw_cov < 0.5 and 0.7 <= cov <= 0.9  # too-narrow bands are widened to ~80%
    assert (cal["q0.5"] == pred["q0.5"]).all()  # the median never moves
    first = cal[cal["cutoff"] == cut[0]]
    assert (first["cal_n"] == 0).all()  # nothing matured before the first cutoff -> no correction
