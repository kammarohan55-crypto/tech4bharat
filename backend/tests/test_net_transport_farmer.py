"""D82: the farmer's own transport cost wins; live advice never falls back to the stale 2015-16 band rates."""

import pytest
from fastapi.testclient import TestClient

from maaru.agent.options import farmer_transport_per_crate
from maaru.costs.net import Scenario, net_per_quintal


def test_live_advice_without_farmer_transport_excludes_it_and_says_so():
    live = net_per_quintal("Tomato", 2000.0, 40.0, Scenario(commission_pct=5, live=True))
    assert "before transport (not entered)" in live.labels
    assert not any("band rates" in lbl for lbl in live.labels)  # stale rates never used live
    stale = net_per_quintal("Tomato", 2000.0, 40.0, Scenario(transport_multiplier=1.0, commission_pct=5))
    assert stale.net_per_quintal < live.net_per_quintal  # backtest path still deducts the stale band cost


def test_farmer_transport_is_used_as_entered():
    per_crate, label = farmer_transport_per_crate(
        {"amount": 20.0, "basis": "per_km", "crates_per_trip": 100, "both_ways": True}, "Tomato", 30.0
    )
    assert per_crate == pytest.approx(20 * 30 * 2 / 100) and "both ways" in label
    r = net_per_quintal(
        "Tomato",
        2000.0,
        30.0,
        Scenario(commission_pct=5, live=True, transport_per_crate=per_crate, transport_label=label),
    )
    assert label in r.labels and "before transport (not entered)" not in r.labels
    assert farmer_transport_per_crate(None, "Tomato", 30.0) is None


def test_case_api_validates_transport_input():
    from maaru.api.main import app

    c = TestClient(app)
    bad = {
        "crop": "Tomato",
        "crates": 10,
        "transport": {"amount": 18, "basis": "per_km"},
    }  # load and legs missing
    assert c.post("/cases", json=bad).status_code == 422
    neg = {"crop": "Tomato", "crates": 10, "transport": {"amount": -5, "basis": "per_crate"}}
    assert c.post("/cases", json=neg).status_code == 422


def test_without_transport_the_advice_states_the_break_even_trip_cost():
    """D82: transport left out -> the sentence says so, plus the per-crate trip cost that cancels the lead."""
    from maaru.agent.options import explain

    o = {"options": [{"mandi": "Far", "net_per_quintal": 2029.17, "price_date": "2026-11-25"}],
         "home": {"mandi": "Near", "net_per_quintal": 1569.37, "price_date": "2026-11-25"},
         "commission_assumed_pct": 5, "transport_entered": False,
         "extra_transport_break_even_per_crate": 68.97}
    en, kn = explain(o, "en"), explain(o, "kn")
    assert "not included: transport" in en and "₹68.97 per crate more than the trip to Near" in en
    assert "₹68.97" in kn and "ಸೇರಿಸಿಲ್ಲ: ವಾಹನ ಖರ್ಚು" in kn
    o["transport_entered"], o["extra_transport_break_even_per_crate"] = True, None
    assert "transport" not in explain(o, "en").split("You decide")[0].split("(")[-1]
