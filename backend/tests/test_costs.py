"""F2 cost model. Prices here are TEST FIXTURE inputs; costs come from config/assumptions.yaml."""

from __future__ import annotations

import pytest

from maaru.config import AssumptionMissing
from maaru.costs.net import Scenario, net_per_quintal, transport_band


def test_hand_computed_tomato_net():
    # Fixture: gross ₹2000/q, 30 km. Assumptions: crate 15 kg -> 100/15 crates/q; 25–50 km band ₹15–30,
    # midpoint 22.5 × multiplier 1.0; crate hire ₹2; commission 5% (sensitivity value).
    r = net_per_quintal("Tomato", 2000, 30, Scenario(transport_multiplier=1.0, commission_pct=5))
    crates = 100 / 15
    assert r.components["commission"] == 100.0
    assert r.components["transport"] == pytest.approx(round(crates * 22.5, 2))
    assert r.components["crate_hire"] == pytest.approx(round(crates * 2, 2))
    assert r.net_per_quintal == pytest.approx(2000 - 100 - crates * 22.5 - crates * 2, abs=0.02)
    assert "before hamali" in r.labels and "before transit loss (break-even mode)" in r.labels
    assert any("sensitivity value 5" in lbl for lbl in r.labels) and any("stale" in lbl for lbl in r.labels)
    assert not r.is_full_net


def test_band_edges():
    assert transport_band(10)["max_km"] == 10  # inclusive upper edge
    assert transport_band(10.01)["max_km"] == 25
    assert transport_band(51)["max_km"] is None  # > 50 km open band


def test_transport_multiplier_scales_and_must_be_on_the_declared_grid():
    a = net_per_quintal("Tomato", 2000, 30, Scenario(1.0, commission_pct=0))
    b = net_per_quintal("Tomato", 2000, 30, Scenario(2.0, commission_pct=0))
    assert b.components["transport"] == pytest.approx(2 * a.components["transport"], abs=0.02)
    with pytest.raises(ValueError, match="declared grid"):
        net_per_quintal("Tomato", 2000, 30, Scenario(1.3, commission_pct=0))


def test_commission_is_never_defaulted():
    with pytest.raises(AssumptionMissing):
        net_per_quintal("Tomato", 2000, 30, Scenario(1.0))  # no commission sensitivity value given


def test_transit_loss_sensitivity_value_is_applied_and_labelled():
    r = net_per_quintal("Tomato", 2000, 60, Scenario(1.0, commission_pct=0, transit_loss_pct=3))
    assert r.components["transit_loss"] == 60.0
    assert "before transit loss (break-even mode)" not in r.labels
    assert any("sensitivity value 3" in lbl for lbl in r.labels)


def test_crops_without_sourced_costs_are_refused():
    for crop in ("Onion", "Potato", "Beans"):
        with pytest.raises(AssumptionMissing, match="no sourced"):
            net_per_quintal(crop, 2000, 30, Scenario(1.0, commission_pct=0))


def test_non_storable_crop_cannot_be_held():
    with pytest.raises(ValueError, match="non-storable"):
        net_per_quintal("Tomato", 2000, 30, Scenario(1.0, commission_pct=0), days_held=7)


def test_bad_inputs_rejected():
    with pytest.raises(ValueError):
        net_per_quintal("Tomato", 0, 30, Scenario(1.0, commission_pct=0))


def test_commission_must_be_on_its_declared_grid():
    with pytest.raises(ValueError, match="declared grid"):
        net_per_quintal("Tomato", 2000, 30, Scenario(1.0, commission_pct=7.3))


def test_real_hamali_and_transit_values_are_deducted_once_filled(monkeypatch):
    """When field data fills hamali/transit loss, they are used and the 'before ...' labels disappear."""
    from maaru import config

    store = config.load_assumptions()
    ham = store.entries["handling.hamali_inr_per_crate"].model_copy(
        update={"value": 3.0, "status": "sourced"}
    )
    tl = store.entries["transit_loss.tomato_pct_of_gross_by_band"].model_copy(
        update={"value": 2.0, "status": "sourced"}
    )
    store.entries["handling.hamali_inr_per_crate"] = ham
    store.entries["transit_loss.tomato_pct_of_gross_by_band"] = tl
    monkeypatch.setattr(config, "assumptions", lambda: store)
    import maaru.costs.net as net

    monkeypatch.setattr(net, "assumptions", lambda: store)
    monkeypatch.setattr(
        net, "get_assumption", lambda path, **kw: config.get_assumption(path, store=store, **kw)
    )
    r = net.net_per_quintal("Tomato", 2000, 30, Scenario(1.0, commission_pct=0))
    assert r.components["hamali"] == pytest.approx(round(100 / 15 * 3.0, 2))  # fixture value ₹3/crate
    assert r.components["transit_loss"] == 40.0  # fixture 2% of ₹2000
    assert "before hamali" not in r.labels and "before transit loss (break-even mode)" not in r.labels


def test_crates_per_quintal_lives_in_units_with_its_label():
    from maaru.costs.units import crates_per_quintal

    value, label = crates_per_quintal("Tomato")
    assert value == pytest.approx(100 / 15) and "stale" in label
    assert crates_per_quintal("Beans") is None


def test_transport_estimate_is_a_labelled_range_from_the_declared_grid():
    from maaru.geo.route import transport_estimate

    e = transport_estimate(
        30.0, 50
    )  # fixture: 30 km, 50 crates -> band 25–50 km (₹15–30), multipliers 1.0–2.0
    assert (e["per_crate_low"], e["per_crate_high"]) == (15.0, 60.0)
    assert (e["per_trip_low"], e["per_trip_high"]) == (750, 3000)
    assert "stale" in e["label"] and "field quotes" in e["label"]


def test_evidence_endpoint_reads_reports_and_labels_status():
    from fastapi.testclient import TestClient

    from maaru.api.main import app

    body = TestClient(app).get("/evidence/summary").json()
    assert body["status"].startswith(("DRAFT", "citable"))
    assert "not opened" in body["lockbox"] and body["limitations"]
    assert {float(s["transport_multiplier"]) for s in body["headline"]["scenarios"]} == {1.0, 1.5, 2.0}


def test_field_quotes_replace_stale_bands(tmp_path, monkeypatch):
    """D61: >= min quotes in a band -> median current ₹/crate, labelled; fewer -> stale band stays."""
    from maaru.costs import field_quotes
    from maaru.costs.net import Scenario, net_per_quintal

    hdr = "quote_id,quote_date,road_km_reported,capacity_value,capacity_unit,charge_basis,amount_inr\n"
    rows = ["q1,2026-11-14,30,100,crates,per_trip,2000",  # 20/crate
            "q2,2026-11-14,40,,,per_crate,25",  # 25/crate
            "q3,2026-11-15,45,1500,kg,per_trip,3000",  # 1500 kg = 100 crates of 15 kg -> 30/crate
            "q4,2026-11-15,8,,,per_crate,6"]  # other band, alone -> ignored  # fmt: skip
    p = tmp_path / "q.csv"
    p.write_text(hdr + "\n".join(rows) + "\n", encoding="utf-8")
    monkeypatch.setattr(field_quotes, "QUOTES_CSV", p)
    monkeypatch.setattr(field_quotes.band_quotes, "__defaults__", ("Tomato", p))
    far = net_per_quintal("Tomato", 1000, 40, Scenario(1.0, 5, None))
    assert any(lbl.startswith("field transport quotes (3 quotes") for lbl in far.labels)
    assert not any("band rates" in lbl for lbl in far.labels)
    from maaru.costs.units import crates_per_quintal

    assert far.components["transport"] == round(25 * crates_per_quintal("Tomato")[0], 2)
    near = net_per_quintal("Tomato", 1000, 8, Scenario(1.0, 5, None))
    assert any("band rates" in lbl for lbl in near.labels)
