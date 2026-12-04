"""Synthetic inputs for arithmetic, report freshness and AI consent. No provider calls."""

from datetime import date

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from maaru.api import main, prod
from maaru.llm import offer_slots
from maaru.offers import OfferIn, compare_offer, market_references

OFFER = {
    "crop": "Onion",
    "quantity": 10,
    "unit": "bags",
    "kg_per_bag": 50,
    "trader_price": 18,
    "price_unit": "kg",
    "trader_deductions": 0,
    "mandi_cost": 1500,
    "trader_payment": "today",
}


def test_quote_comparison_and_price_needed_to_match():
    body = OfferIn(**OFFER, mandi_price_per_quintal=2200, mandi_payment="later")
    out = compare_offer(body, None)
    assert (out["trader_net"], out["mandi_net"], out["difference"]) == (9000, 9500, 500)
    assert (out["break_even_price"], out["break_even_unit"]) == (19, "kg")
    assert (out["basis"], out["trader_payment"], out["mandi_payment"]) == ("quoted", "today", "later")


def test_missing_cost_stays_unknown_and_stale_report_blocks_estimate():
    body = OfferIn(**{**OFFER, "mandi_cost": None}, mandi_price_per_quintal=2200)
    out = compare_offer(body, None)
    assert out["mandi_gross"] == 11000 and out["reason"] == "missing_cost"
    assert out["mandi_net"] is out["difference"] is out["break_even_price"] is None
    body = OfferIn(**OFFER)
    out = compare_offer(body, {"fresh": False, "price_per_quintal": 2200})
    assert out["mandi_gross"] is None and out["reason"] == "stale_reference"


def test_container_quote_and_deduction():
    body = OfferIn(
        **{
            **OFFER,
            "quantity": 6,
            "unit": "crates",
            "kg_per_bag": 25,
            "price_unit": "crate",
            "trader_price": 500,
            "mandi_cost": 95,
            "trader_deductions": 100,
        },
        mandi_price_per_quintal=2143.21,
    )
    out = compare_offer(body, None)
    assert out["weight_kg"] == 150
    assert out["trader_net"] == 2900 and out["mandi_net"] == 3119.82
    assert out["break_even_price"] == 536.64
    with pytest.raises(ValidationError):
        OfferIn(**{**OFFER, "price_unit": "crate"})


def test_references_keep_exact_grade_and_skip_intraday_and_ambiguous_rows():
    data = [
        ("FAQ", "2026-11-27", "S3b", 2000),
        ("FAQ", "2026-11-28", "S3b", 2200),
        ("FAQ", "2026-11-29", "S3", 2500),
        ("FAQ", "2026-11-29", "S3b", 2600),
        ("Average", "2026-11-28", "S3b", 2100),
        ("Average", "2026-11-28", "S3b", 2150),
        ("Average", "2026-11-27", "S3b", 1900),
    ]
    frame = pd.DataFrame(data, columns=["grade", "date", "source", "modal_price"]).assign(
        commodity="Onion",
        market="Kolar",
        variety="Local",
        district="Kolar",
    )
    frame["date"] = pd.to_datetime(frame["date"])
    out = market_references(frame, "Onion", "kolar", date(2026, 11, 29))
    assert out["districts"] == ["Kolar"]
    latest = {r["grade"]: r for r in out["rows"]}
    assert latest["FAQ"]["fresh"] and latest["FAQ"]["price_per_quintal"] == 2200
    assert not latest["Average"]["fresh"] and latest["Average"]["price_per_quintal"] == 1900


def test_offer_routes_consent_and_reference_validation(monkeypatch):
    c = TestClient(main.app)
    assert c.post("/offers/intake/text", json={"text": "fixture"}).status_code == 403
    assert (
        c.post("/offers/intake/audio", files={"file": ("fixture.wav", b"fake", "audio/wav")}).status_code
        == 403
    )
    monkeypatch.setattr(main, "_completed_price_board", lambda: (None, None))
    assert c.get("/offers/markets", params={"crop": "Onion"}).json() == {"rows": [], "districts": []}
    assert c.post("/offers/check", json={**OFFER, "reference_id": "a" * 64}).status_code == 409
    monkeypatch.setattr(main, "_require_consent", lambda *_: None)
    monkeypatch.setattr(offer_slots, "extract", lambda _: offer_slots.OfferSlots(trader_price=18))
    accepted = c.post("/offers/intake/text", json={"text": "fixture", "consent": True})
    assert accepted.json()["slots"]["trader_price"] == 18
    assert accepted.json()["slots"]["mandi_cost"] is None


def test_offer_intake_shares_existing_rate_limit(monkeypatch):
    c = TestClient(prod.app)
    monkeypatch.setitem(prod.LIMITS, "/intake/text", 1)
    monkeypatch.setattr(prod, "_hits", prod.defaultdict(prod.deque))
    assert c.post("/api/intake/text", json={"text": "fixture"}).status_code == 403
    assert c.post("/api/offers/intake/text", json={"text": "fixture"}).status_code == 429


def test_completed_price_board_reads_the_captured_refresh(monkeypatch):
    frame = pd.DataFrame({"commodity": ["Onion"]})
    first = main.live.Refresh("first", [], [{"complete": True}])
    second = main.live.Refresh("second", [], [{"complete": True}])
    snapshots = iter((first, second))
    monkeypatch.setattr(main.live, "last_refresh", lambda: next(snapshots))
    reads = []

    def load(ref):
        reads.append(ref)
        return frame, {}

    monkeypatch.setattr(main.live, "load_refresh", load)
    ref, result = main._completed_price_board()
    assert ref is first and result is frame and reads == [first]


def test_offer_requires_explicit_deductions():
    with pytest.raises(ValidationError):
        OfferIn(**{key: value for key, value in OFFER.items() if key != "trader_deductions"})


def test_offer_requires_measured_container_weight():
    with pytest.raises(ValidationError):
        OfferIn(**{**OFFER, "crop": "Tomato", "unit": "crates", "kg_per_bag": None})


def test_break_even_uses_smallest_rate_matching_rounded_take_home():
    offer = OfferIn(
        **{**OFFER, "quantity": 1.5, "unit": "kg", "kg_per_bag": None, "mandi_cost": 0.01},
        mandi_price_per_quintal=100,
    )
    out = compare_offer(offer, None)
    assert out["mandi_net"] == 1.49
    assert out["break_even_price"] == 0.99


def test_price_reference_rejects_invalid_prices_and_units():
    frame = pd.DataFrame(
        {
            "grade": ["FAQ", "Local", "Other"],
            "unit": ["INR/quintal", "INR/quintal", "INR/kg"],
            "modal_price": [2400, float("inf"), 24],
        }
    ).assign(
        commodity="Onion", market="Kolar", variety="Onion", district="Kolar",
        source="S3b", date=pd.Timestamp("2026-11-28"),
    )
    rows = market_references(frame, "Onion", None, date(2026, 11, 29))["rows"]
    assert [r["price_per_quintal"] for r in rows] == [2400]
