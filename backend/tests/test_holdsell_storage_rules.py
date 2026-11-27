"""F17 v3 storage limits (protocol section 7): safe periods block windows, kharif onion barely stores,
sourced losses replace the grid only per crop, and every default call is exactly v2."""

import math

import pandas as pd
import pytest
from typer.testing import CliRunner

from maaru.cli import app as cli_app
from maaru.data.crops import storage_crops
from maaru.holdsell import gates as G
from maaru.holdsell.decide import (
    BEYOND_SAFE_STORAGE,
    NOT_STORABLE_NOW,
    Costs,
    decide,
    storage_blocks,
)
from maaru.holdsell.storage_rules import sourced_loss, storage_rules, validate_storage_rules

ZERO = Costs(commission=0.0, loss_per_month=0.0, rent_per_month=0.0, interest_per_month=0.0)


def _w(h: int, p10: float, p50: float | None = None, p90: float | None = None) -> dict:
    p50 = p10 + 100 if p50 is None else p50
    p90 = p50 + 100 if p90 is None else p90
    return {"h": h, "days_to_window": 30 * h, "p10": p10, "p50": p50, "p90": p90}


# ---- config ----------------------------------------------------------------------------------------------


def test_storage_config_validates_and_covers_every_advisable_crop():
    assert validate_storage_rules() == []
    rules = storage_rules()
    advisable = {c["key"] for c in storage_crops() if c.get("advise")}
    assert set(rules) == advisable and len(rules) == 23
    for r in rules.values():
        assert r.max_hold_source.startswith("http")
        # a design limit must say where its facts come from; a sourced limit is a WDRA shelf life
        assert r.max_hold_status == "design" or "wdra.gov.in" in r.max_hold_source
    onion = rules["onion"]
    assert onion.storage_form == "ventilated_shed"
    assert onion.max_hold_months == 4 and onion.safe_issue_months == (4, 5, 6, 7)
    assert onion.off_season_max_hold_months == 1
    assert rules["potato"].storage_form == "cold_store" and rules["potato"].max_hold_months == 6


def test_cli_config_validate_checks_storage_limits():
    result = CliRunner().invoke(cli_app, ["config", "validate"])
    assert result.exit_code == 0, result.output
    assert "storage limits" in result.output and result.output.count("PASS") >= 2


def test_validation_lists_every_broken_storage_field():
    crops = [
        {
            "key": "x",
            "names": ["X"],
            "advise": True,
            "storage_form": "barn",
            "max_hold_months": 0,
            "max_hold_status": "guess",
            "max_hold_source": "",
            "safe_issue_months": [0, 13],
            "storage_loss": "storage_loss.nope",
        },
        {"key": "ctx", "names": ["C"], "advise": False},  # context series need no storage fields
    ]
    problems = "\n".join(validate_storage_rules(crops))
    for needle in ("storage_form", "max_hold_months", "max_hold_status", "max_hold_source",
                   "safe_issue_months", "storage_loss.nope"):
        assert needle in problems
    assert "ctx" not in problems
    with pytest.raises(ValueError, match="storage rules invalid"):
        storage_rules(crops)


def test_only_sourced_losses_are_returned():
    onion, potato = sourced_loss("onion"), sourced_loss("potato")
    assert onion is not None and onion.pct_per_month == pytest.approx(14.3)
    assert onion.source.startswith("https://icar.org.in")
    # the monthly rate reproduces ICAR's "up to 46% in four months" when compounded as decide.gain does
    assert 1 - (1 - onion.pct_per_month / 100) ** 4 == pytest.approx(0.46, abs=0.005)
    assert potato is not None
    assert 1 - (1 - potato.pct_per_month / 100) ** 8 == pytest.approx(0.0526, abs=0.001)
    assert sourced_loss("wheat") is None  # field_pending: never defaulted
    assert sourced_loss("not_a_crop") is None


# ---- decide() --------------------------------------------------------------------------------------------


def test_windows_beyond_the_safe_period_are_blocked():
    w = [_w(1, 2450), _w(4, 2500), _w(6, 2900)]  # h=6 has the biggest P10 gain
    on = {1: True, 4: True, 6: True}
    free = decide(2400, w, ZERO, slice_enabled=on)
    assert free["state"] == "HOLD" and free["chosen"]["h"] == 6
    capped = decide(2400, w, ZERO, slice_enabled=on, max_hold_months=4)
    assert capped["state"] == "HOLD" and capped["chosen"]["h"] == 4
    by_h = {r["h"]: r["blocked"] for r in capped["windows"]}
    assert by_h == {1: [], 4: [], 6: [BEYOND_SAFE_STORAGE]}
    # when only the unsafe window pays, there is no hold
    only_far = [_w(1, 2300, 2350), _w(6, 2900)]
    out = decide(2400, only_far, ZERO, slice_enabled={1: True, 6: True}, max_hold_months=4)
    assert out["state"] != "HOLD" and out["chosen"] is None


def test_kharif_month_onion_holds_are_blocked_and_rabi_holds_allowed():
    onion = storage_rules()["onion"]
    w = [_w(1, 2300, 2350), _w(2, 2700), _w(3, 2800), _w(4, 2900)]
    on = {1: True, 2: True, 3: True, 4: True}
    for kharif_month in (10, 11, 12, 1, 2, 3, 8, 9):
        out = decide(2400, w, ZERO, slice_enabled=on, **onion.limits(kharif_month))
        by_h = {r["h"]: r["blocked"] for r in out["windows"]}
        assert by_h[1] == []  # kharif onion may be held about a month (protocol v3 section 7)
        assert all(by_h[h] == [NOT_STORABLE_NOW] for h in (2, 3, 4)), (kharif_month, by_h)
        assert out["state"] != "HOLD" and out["chosen"] is None
    for rabi_month in (4, 5, 6, 7):
        out = decide(2400, w, ZERO, slice_enabled=on, **onion.limits(rabi_month))
        assert out["state"] == "HOLD" and out["chosen"]["h"] == 4
        assert all(not r["blocked"] for r in out["windows"])


def test_storage_blocks_rules_and_argument_checks():
    assert storage_blocks(9) == []  # no limits: nothing blocked
    assert storage_blocks(6, max_hold_months=6) == []  # the limit itself is allowed
    assert storage_blocks(6.5, max_hold_months=6) == [BEYOND_SAFE_STORAGE]
    # off-season default is 0 months: not storable at all
    assert storage_blocks(1, safe_issue_months=[4], issue_month=10) == [NOT_STORABLE_NOW]
    assert storage_blocks(
        6, max_hold_months=4, safe_issue_months=[4], issue_month=10, off_season_max_hold_months=1
    ) == [BEYOND_SAFE_STORAGE, NOT_STORABLE_NOW]
    with pytest.raises(ValueError, match="issue_month"):
        decide(2400, [_w(1, 2500)], ZERO, slice_enabled={1: True}, safe_issue_months=[4])
    with pytest.raises(ValueError):
        storage_blocks(1, issue_month=13)


def test_decide_default_call_is_unchanged():
    w = [_w(1, 2450), _w(2, 2380, 2500), _w(6, 2900)]
    on = {1: True, 2: True, 6: False}
    base = decide(2400, w, ZERO, slice_enabled=on, cash_need_days=100)
    explicit_none = decide(
        2400, w, ZERO, slice_enabled=on, cash_need_days=100,
        max_hold_months=None, safe_issue_months=None, issue_month=None,
    )
    assert base == explicit_none
    assert set(base) == {"state", "net_now", "chosen", "windows", "excluded_costs", "cost_labels"}
    assert [r["blocked"] for r in base["windows"]] == [[], [], ["slice_not_enabled", "cash_needed_sooner"]]
    # issue month alone (no limits) changes nothing
    assert decide(2400, w, ZERO, slice_enabled=on, cash_need_days=100, issue_month=10) == base


# ---- gates -----------------------------------------------------------------------------------------------


def test_central_costs_default_is_v2_and_crop_loss_only_when_sourced():
    v2 = G.central_costs()
    v2_values = (v2.commission, v2.loss_per_month, v2.rent_per_month, v2.interest_per_month)
    assert v2_values == (0.05, 0.01, 10.0, 0.01)
    assert v2.labels == ("cost grid central point (design sensitivity values, not observed)",)
    assert v2.fixed_per_q == 0.0 and v2.paid_months is None
    onion = G.central_costs("onion")
    assert onion.loss_per_month == pytest.approx(0.143)
    assert (onion.commission, onion.rent_per_month, onion.interest_per_month) == (0.05, 10.0, 0.01)
    assert any("icar.org.in" in lab for lab in onion.labels)
    assert G.central_costs("potato").loss_per_month == pytest.approx(0.0067)
    wheat = G.central_costs("wheat")  # field_pending loss -> grid centre, labelled
    assert wheat.loss_per_month == v2.loss_per_month and "not sourced" in wheat.labels[-1]
    by_crop = G.central_costs_by_crop(["onion", "wheat"])
    assert by_crop["onion"] == onion and by_crop["wheat"] == wheat


def _bt_frames():
    """One onion episode issued on the first Monday of October 2020 (kharif month), horizons 1 and 2."""
    t = pd.Timestamp("2020-10-05")  # a Monday, day <= 7
    base = math.log(1000.0)
    model = pd.DataFrame(
        {
            "crop": ["onion", "onion"],
            "issue": [t, t],
            "h": [1, 2],
            "base_log": [base, base],
            "q0.1": [math.log(1.05), math.log(1.10)],
            "y": [math.log(1.02), math.log(1.30)],
        }
    )
    b1 = pd.DataFrame(
        {"crop": ["onion", "onion"], "issue": [t, t], "h": [1, 2], "q0.1": [math.log(1.20), math.log(1.01)]}
    )
    return model, b1


def test_decision_backtest_default_is_unchanged():
    model, b1 = _bt_frames()
    bt = G.decision_backtest(model, b1, ZERO)
    r = bt.iloc[0]
    assert len(bt) == 1
    assert r["model_h"] == 2 and r["model_gain"] == pytest.approx(300.0)  # largest P10 gain, no limits
    assert r["seasonal_h"] == 1 and r["seasonal_gain"] == pytest.approx(20.0)
    assert r["best_possible"] == pytest.approx(300.0) and r["price0"] == pytest.approx(1000.0)
    pd.testing.assert_frame_equal(bt, G.decision_backtest(model, b1, ZERO, costs_by_crop=None, storage=None))
    # a rule that binds nothing for this episode leaves the result identical
    loose = {"onion": storage_rules()["onion"].__class__(
        crop="onion", storage_form="warehouse", max_hold_months=12, max_hold_status="design",
        max_hold_source="https://example.invalid", storage_loss="storage_loss.onion")}
    pd.testing.assert_frame_equal(bt, G.decision_backtest(model, b1, ZERO, storage=loose))


def test_decision_backtest_respects_storage_rules_and_crop_costs():
    model, b1 = _bt_frames()
    rules = storage_rules()
    bt = G.decision_backtest(model, b1, ZERO, storage=rules).iloc[0]
    # October is a kharif month: only the 1-month hold is allowed (model, seasonal rule and oracle)
    assert bt["model_h"] == 1 and bt["model_gain"] == pytest.approx(20.0)
    assert bt["seasonal_h"] == 1 and bt["best_possible"] == pytest.approx(20.0)
    # rabi month (May): both horizons allowed again
    may = model.assign(issue=pd.Timestamp("2020-05-04"))
    b1_may = b1.assign(issue=pd.Timestamp("2020-05-04"))
    assert G.decision_backtest(may, b1_may, ZERO, storage=rules).iloc[0]["model_h"] == 2
    # per-crop costs: 50% loss a month wipes out every hold for onion only
    heavy = Costs(commission=0.0, loss_per_month=0.5, rent_per_month=0.0, interest_per_month=0.0)
    out = G.decision_backtest(model, b1, ZERO, costs_by_crop={"onion": heavy}).iloc[0]
    assert pd.isna(out["model_h"])
    assert out["model_gain"] == 0.0 and out["seasonal_gain"] == 0.0
    assert G.decision_backtest(model, b1, ZERO, costs_by_crop={"wheat": heavy}).iloc[0]["model_h"] == 2
