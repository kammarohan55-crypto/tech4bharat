"""D83: live advice uses only the farmer's own costs (else left out and named); known figures are hints."""

import pytest
from fastapi.testclient import TestClient

from maaru.agent.options import explain
from maaru.contacts import contacts, market_key
from maaru.costs.known import known_costs
from maaru.costs.net import Scenario, net_per_quintal


def test_live_advice_applies_nothing_the_farmer_did_not_enter():
    r = net_per_quintal("Tomato", 2000.0, 40.0, Scenario(live=True))
    assert r.net_per_quintal == 2000.0  # no commission grid, no 2015-16 crate hire, no band rates
    for lbl in ("before commission (not entered)", "before crate hire (not entered)",
                "before transit loss (not entered)", "before transport (not entered)", "before hamali"):
        assert lbl in r.labels


def test_farmer_costs_are_used_exactly_as_entered():
    sc = Scenario(
        live=True, commission_pct=7.5, crate_hire_per_crate=3, hamali_per_crate=4, transit_loss_pct=2
    )
    r = net_per_quintal("Tomato", 2000.0, 40.0, sc)
    crates_per_q = r.components["crate_hire"] / 3
    # hand check: 7.5% and 2% of 2000, plus (3 + 4) per crate
    assert r.components["commission"] == 150.0 and r.components["transit_loss"] == 40.0
    assert r.components["hamali"] == pytest.approx(4 * crates_per_q, abs=0.01)
    expected = 2000 - 150 - 40 - 7 * crates_per_q - r.components["transport"]
    assert r.net_per_quintal == pytest.approx(expected, abs=0.02)
    assert "commission: your 7.5%" in r.labels and "crate hire: your Rs 3/crate" in r.labels
    with pytest.raises(ValueError):
        net_per_quintal("Tomato", 2000.0, 40.0, Scenario(live=True, hamali_per_crate=-1))


def test_backtest_path_is_unchanged():
    r = net_per_quintal("Tomato", 2000.0, 30.0, Scenario(transport_multiplier=1.0, commission_pct=5))
    assert r.components["crate_hire"] > 0  # the sourced (stale) Rs 2/crate still applies in the backtest
    assert any("sensitivity value 5" in lbl for lbl in r.labels)


def test_api_accepts_any_real_commission_and_validates_costs():
    from maaru.api.main import app

    c = TestClient(app)
    base = {"crop": "Tomato", "intent": "sell", "crates": 20, "lang": "kn"}
    assert c.post("/cases", json={**base, "commission_pct": 7}).status_code == 200  # off the old grid
    assert c.post("/cases", json=base).status_code == 200  # commission not known: allowed, named in advice
    assert c.post("/cases", json={**base, "commission_pct": 31}).status_code == 422
    assert c.post("/cases", json={**base, "sell_costs": {"hamali": -1}}).status_code == 422
    assert c.post("/cases", json={**base, "sell_costs": {"transit_loss_pct": 101}}).status_code == 422


def test_caveat_names_every_cost_left_out_in_both_languages():
    o = {"options": [{"mandi": "Near", "net_per_quintal": 1500.0, "price_date": "2026-11-25"}],
         "home": {"mandi": "Near", "net_per_quintal": 1500.0, "price_date": "2026-11-25"},
         "entered": {"commission": False, "crate_hire": True, "hamali": False, "transit_loss": True,
                     "transport": True}}
    en, kn = explain(o, "en"), explain(o, "kn")
    assert "not included: commission, loading charge (hamali)" in en and "crate hire" not in en
    assert "ಕಮಿಷನ್" in kn and "ಹಮಾಲಿ" in kn
    o["entered"] = dict.fromkeys(o["entered"], True)
    assert "not included" not in explain(o, "en")


def test_known_costs_cite_their_source_and_flag_old_figures():
    sell = known_costs("sell")["fields"]
    assert sell["crate_hire"]["value"] == 2 and sell["crate_hire"]["old"] is True
    assert sell["crate_hire"]["dated"] == "2015-16" and sell["crate_hire"]["source"].startswith("https://")
    assert sell["commission_pct"]["value"] is None and sell["hamali"]["value"] is None
    store = known_costs("store", "onion")["fields"]
    assert store["loss"]["value"] == 14.3 and store["loss"]["source_name"]["kn"]
    assert store["interest"]["value"] == 7 and store["interest"]["on_time_value"] == 4
    assert known_costs("store", "paddy")["fields"]["rent"]["lookup"] == "cwc"
    assert known_costs("store", "onion")["fields"]["rent"]["lookup"] is None
    with pytest.raises(ValueError):
        known_costs("other")


def test_contacts_are_official_and_matchable():
    d = contacts()
    assert {h["display"] for h in d["helplines"]} >= {"1800-425-1552"}
    assert market_key("Kolar APMC") == market_key("KOLAR") == "kolar" and "kolar" in d["mandis"]
    for e in [*d["helplines"], *d["mandis"].values()]:
        assert e["source"].startswith("https://") and e["checked"]


def test_mini_truck_hire_estimate_is_the_published_rate_cards():
    """D85: route estimate = base fare + per-km rate x road km (one way), low-high across the cited cards."""
    from maaru.config import get_assumption
    from maaru.geo.route import hire_estimate

    cards = get_assumption("transport.mini_truck_hire_rate_cards").value
    e = hire_estimate(26.0, 50)
    assert e["per_trip_low"] == round(min(c["base_fare"] + c["per_km_low"] * 26 for c in cards))
    assert e["per_trip_high"] == round(max(c["base_fare"] + c["per_km_high"] * 26 for c in cards))
    assert e["per_crate_low"] == round(e["per_trip_low"] / 50, 1) and e["one_way"] is True
    assert all(s["url"].startswith("https://") and s["checked"] for s in e["sources"])
