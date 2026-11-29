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
    assert decide(2400, w, ZERO, slice_enabled={2: False})["state"] == "RESEARCH_ONLY"
    assert decide(2400, w, ZERO, slice_enabled={2: True}, cash_need_days=30)["state"] == "UNCERTAIN"
    assert decide(2400, w, ZERO, slice_enabled={2: True}, guards=("policy_shock",))["state"] == "WITHHELD"
    low = [{"h": 2, "days_to_window": 60, "p10": 2000, "p50": 2300, "p90": 2500}]
    assert decide(2400, low, ZERO, slice_enabled={2: True})["state"] == "SELL_NOW"
    # never a sell call from an uncertified slice or with a guard tripped
    assert decide(2400, low, ZERO, slice_enabled={2: False})["state"] == "RESEARCH_ONLY"
    assert decide(2400, low, ZERO, slice_enabled={2: True}, guards=("out_of_range",))["state"] == "WITHHELD"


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


def test_one_time_charge_is_paid_in_full_for_short_holds_and_blocks_longer_ones():
    # Rs 60/q one-time for 6 months: a 1-month hold still pays all 60 (not 60/6)
    c = Costs(
        commission=0.0,
        loss_per_month=0.0,
        rent_per_month=0.0,
        interest_per_month=0.0,
        fixed_per_q=60.0,
        paid_months=6,
    )
    assert gain(2430, 2400, 1, c) == pytest.approx(-30.0)
    w = [
        {"h": 1, "days_to_window": 30, "p10": 2430, "p50": 2500, "p90": 2600},
        {"h": 9, "days_to_window": 270, "p10": 3000, "p50": 3200, "p90": 3400},
    ]
    out = decide(2400, w, c, slice_enabled={1: True, 9: True})
    assert out["state"] == "UNCERTAIN"  # h=1 P10 gain < 0; h=9 is beyond the paid storage period
    assert "beyond_paid_storage" in out["windows"][1]["blocked"]
    r = break_even_rent(2700, 2400, 3, c)
    c2 = Costs(commission=0.0, loss_per_month=0.0, rent_per_month=r, interest_per_month=0.0, fixed_per_q=60.0)
    assert gain(2700, 2400, 3, c2) == pytest.approx(0.0, abs=1e-9)


def _fake_release(tmp_path, monkeypatch):
    import json

    from maaru.holdsell import advice

    rel = {
        "issued_at": "2026-11-26T00:00:00+00:00",
        "crops": {
            "paddy": {
                "base_price": 2400.0,
                "slices": {"1": "enabled"},
                "guards": [],
                "windows": [{"h": 1, "days_to_window": 30, "p10": 2600.0, "p50": 2700.0, "p90": 2800.0}],
            }
        },
    }
    monkeypatch.setattr(advice, "release", lambda: json.loads(json.dumps(rel)))


def test_advice_rejects_impossible_inputs(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from maaru.api.main import app

    _fake_release(tmp_path, monkeypatch)
    c = TestClient(app)
    bads = ({"rent": -50}, {"commission_pct": 120}, {"offer": -1}, {"rent_unit": "sack"}, {"quantity": 0})
    for bad in bads:
        assert c.post("/storage/advice", json={"crop": "paddy", **bad}).status_code == 422, bad


def test_advice_withholds_gains_when_a_cost_is_missing(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from maaru.api.main import app

    _fake_release(tmp_path, monkeypatch)
    c = TestClient(app)
    full = {
        "crop": "paddy",
        "commission_pct": 0,
        "rent": 10,
        "loss_pct": 0,
        "interest_pct": 0,
        "store_place": "home",
    }
    full["quantity"] = 20
    ok = c.post("/storage/advice", json=full).json()
    assert ok["state"] == "HOLD" and ok["windows"][0]["gain_p10_total"] == pytest.approx(3800.0)
    part = c.post("/storage/advice", json={k: v for k, v in full.items() if k != "loss_pct"}).json()
    assert part["state"] == "NEEDS_COSTS" and part["missing_costs"] == ["loss"]
    assert part["windows"][0]["gain_p10"] is None and part["chosen"] is None
    no_rent = c.post("/storage/advice", json={k: v for k, v in full.items() if k != "rent"}).json()
    assert no_rent["windows"][0]["break_even_rent_p10"] == pytest.approx(200.0)  # rent alone unknown


def test_offer_gets_the_forecast_change_not_index_rupees(monkeypatch):
    from fastapi.testclient import TestClient

    from maaru.api.main import app

    _fake_release(None, monkeypatch)  # index 2400 -> P10 2600 (+8.33%)
    c = TestClient(app)
    full = {
        "crop": "paddy",
        "commission_pct": 0,
        "rent": 0,
        "loss_pct": 0,
        "interest_pct": 0,
        "store_place": "home",
    }
    r = c.post("/storage/advice", json={**full, "offer": 1200}).json()  # a mandi/grade at half the index
    assert r["windows"][0]["p10"] == pytest.approx(1300.0)  # 1200 x 2600/2400, not the index's Rs 2600
    assert r["windows"][0]["gain_p10"] == pytest.approx(100.0)


def test_b1_leave_one_year_out_matches_brute_force_with_ties_and_nan():
    import numpy as np
    import pandas as pd

    from maaru.holdsell.targets import b1_loo_median

    rng = np.random.default_rng(7)
    rows = []
    for crop in ("a", "b"):
        for y in range(2005, 2016):
            for wk in (1, 2, 3):
                for h in (1, 3):
                    v = float(rng.integers(0, 4)) / 10  # few distinct values -> many ties
                    y_val = np.nan if rng.random() < 0.15 else v
                    issue = pd.Timestamp.fromisocalendar(y, wk, 1)
                    rows.append({"crop": crop, "issue": issue, "h": h, "y": y_val})
    df = pd.DataFrame(rows).sample(frac=1, random_state=1)
    got = b1_loo_median(df)
    iso = df["issue"].dt.isocalendar().week.astype(int)
    for i, r in df.iterrows():
        if np.isnan(r["y"]):
            assert np.isnan(got[i])
            continue
        same = (df["crop"] == r["crop"]) & (iso == iso[i]) & (df["h"] == r["h"]) & (df.index != i)
        others = df.loc[same, "y"].dropna()
        exp = np.median(others) if len(others) else np.nan
        assert (np.isnan(exp) and np.isnan(got[i])) or got[i] == pytest.approx(exp)


def test_walk_forward_trains_only_on_labels_matured_before_each_fold():
    import pandas as pd

    from maaru.holdsell import evaluate as E
    from maaru.holdsell.targets import make_targets

    weeks = pd.date_range("2012-01-02", "2017-12-25", freq="W-MON")
    idx = pd.DataFrame({"crop": "a", "week": weeks, "log_index": [0.001 * i for i in range(len(weeks))]})
    rows = make_targets(idx, horizons=(1, 6))
    seen = []

    def spy(train, test):
        seen.append((train["target_end"].max(), test["issue"].min()))
        return test.assign(**{q: 0.0 for q in E.QCOLS})

    E.walk_forward(rows, spy, end="2017-06-30")
    assert seen and all(tmax < tmin for tmax, tmin in seen)


def test_warehouse_trip_is_never_assumed(monkeypatch):
    from fastapi.testclient import TestClient

    from maaru.api.main import app

    _fake_release(None, monkeypatch)
    c = TestClient(app)
    base = {"crop": "paddy", "commission_pct": 0, "rent": 10, "loss_pct": 0, "interest_pct": 0}
    unknown = c.post("/storage/advice", json=base).json()  # place not stated -> unknown, gains withheld
    assert "store_place" in unknown["missing_costs"] and unknown["windows"][0]["gain_p10"] is None
    wh = c.post("/storage/advice", json={**base, "store_place": "warehouse"}).json()
    assert "store_transport" in wh["missing_costs"] and wh["state"] == "NEEDS_COSTS"
    paid = c.post("/storage/advice", json={**base, "store_place": "warehouse", "move_cost": 40}).json()
    home = c.post("/storage/advice", json={**base, "store_place": "home"}).json()
    assert paid["missing_costs"] == [] and home["missing_costs"] == []
    assert paid["windows"][0]["gain_p10"] == pytest.approx(home["windows"][0]["gain_p10"] - 40)
