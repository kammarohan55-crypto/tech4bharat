"""The simple Store tab (D88): plain price reasoning and the four-question plan, hand-checked.

The fake release copies the real paddy numbers of the 28 Nov 2026 release
(reports/storage/20261128T063718Z_release), so the hand checks below stay fixed when a new weekly release is
published.
"""

import json
import re
from datetime import date

import pytest

PADDY = {
    "kn": "ಭತ್ತ",
    "base_week": "2026-11-16",
    "base_price": 3245.0,
    "msp": {"crop_year": "2026-27", "price": 2441.0},
    "slices": {"1": "research", "3": "research", "6": "research"},
    "guards": [],
    "windows": [
        {
            "h": 1,
            "window_start": "2026-12-28",
            "days_to_window": 35,
            "p10": 3014.0,
            "p50": 3202.0,
            "p90": 3483.0,
        },
        {
            "h": 3,
            "window_start": "2027-03-01",
            "days_to_window": 98,
            "p10": 2924.0,
            "p50": 3204.0,
            "p90": 3593.0,
        },
        {
            "h": 6,
            "window_start": "2027-05-24",
            "days_to_window": 182,
            "p10": 2705.0,
            "p50": 3170.0,
            "p90": 3872.0,
        },
    ],
    "accuracy": {
        "by_h": {
            "3": {
                "n": 127,
                "typical_error_pct": 5.0,
                "range_held_of_10": 8,
                "first_year": 2015,
                "last_year": 2025,
            }
        }
    },
    "evidence": {
        "base_rates": {
            "3": {
                "years": 24,
                "years_up": 18,
                "median_change_pct": 3.480620751337038,
                "first_year": 2002,
                "last_year": 2025,
            }
        },
        "drivers": [
            {"family": "msp", "direction": "down", "values": {"vs_msp_pct": 32.9}},
            {"family": "price", "direction": "up", "values": {"vs_52w_pct": 33.2}},
            {"family": "season", "direction": "up", "values": {}},
        ],
    },
}


def _release(monkeypatch, **crops):
    from maaru.holdsell import advice

    rel = {"issued_at": "2026-11-28T06:37:18+00:00", "crops": crops}
    monkeypatch.setattr(advice, "release", lambda: json.loads(json.dumps(rel)))
    monkeypatch.setattr(advice, "live_controls", lambda: {})


def _today(monkeypatch, d: date):
    from maaru.costs import cwc

    monkeypatch.setattr(cwc, "market_date", lambda: d)


def _client():
    from fastapi.testclient import TestClient

    from maaru.api.main import app

    return TestClient(app)


def _numbers(text: str) -> set[float]:
    return {float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def test_plain_paddy_reads_like_the_approved_example(monkeypatch):
    _release(monkeypatch, paddy=PADDY)
    en = _client().get("/storage/plain", params={"crop": "paddy", "lang": "en"}).json()
    assert en["headline"] == (
        "Latest Karnataka price: ₹3,245 a quintal (week of 16 Nov). In March: likely about the "
        "same, between ₹2,924 and ₹3,593."
    )
    assert en["direction"] == "same" and en["change_pct"] == -1.3  # |-1.3%| < the measured ±5% error
    season, now, so = en["points"]
    assert season == (
        "In 18 of the last 24 years (2002–2025), paddy was higher in March than in November (usually +3.5%)."
    )
    assert now.startswith("Today's price is 33% above the government support price (MSP ₹2,441).")
    assert so == "So we expect about ₹3,204 in March: about the same as now."
    assert "±5%" in en["trust"] and "8 times in 10" in en["trust"]
    assert en["research_note"] and en["guard_notes"] == [] and en["cwc_commodity"] == "paddy_non_basmati"
    money = en["money"]  # sourced rates for the four buttons: KCC 7% / 4% on time (PIB), e-NWR 7% <= 6 months
    assert money["own"]["pct_per_year"] == 0 and money["kcc"]["pct_per_year"] == 7
    assert money["kcc_on_time"]["pct_per_year"] == 4 and money["nwr"]["max_months"] == 6
    assert all(m["source"].startswith("https://") for k, m in money.items() if k != "own")
    kn = _client().get("/storage/plain", params={"crop": "paddy", "lang": "kn"}).json()
    assert "ಮಾರ್ಚ್" in kn["headline"] and "₹3,245" in kn["headline"] and len(kn["points"]) == 3
    assert not re.search(r"[A-Za-z]{3,}", " ".join([kn["headline"], *kn["points"]]).replace("MSP", ""))


def test_every_number_in_the_plain_text_comes_from_the_release(monkeypatch):
    _release(monkeypatch, paddy=PADDY)
    allowed = {3245, 2924, 3204, 3593, 2441, 18, 24, 2002, 2025, 3.5, 33, 5, 8, 10, 3, 2015, 16, 20}
    for lang in ("en", "kn"):
        p = _client().get("/storage/plain", params={"crop": "paddy", "lang": lang}).json()
        text = " ".join([p["headline"], *p["points"], p["trust"], p["research_note"]])
        assert _numbers(text) <= allowed, _numbers(text) - allowed


def test_direction_needs_a_change_bigger_than_the_typical_error(monkeypatch):
    up = json.loads(json.dumps(PADDY))
    up["windows"][1]["p50"] = 3245 * 1.06  # +6% > ±5%
    _release(monkeypatch, paddy=up)
    p = _client().get("/storage/plain", params={"crop": "paddy", "lang": "en"}).json()
    assert p["direction"] == "up" and "likely higher" in p["headline"]


def test_plan_cwc_with_kcc_loan_hand_check(monkeypatch):
    _release(monkeypatch, paddy=PADDY)
    _today(monkeypatch, date(2026, 12, 1))
    body = {
        "crop": "paddy",
        "quantity": 10,
        "bag_kg": 50,
        "place": "cwc",
        "warehouse": "Tumkur",
        "money": "kcc",
        "cash": "six",
    }
    r = _client().post("/storage/plan", json=body).json()
    # CWC 2026-27, Tumkur (category 780), paddy 50 kg bag: 959 paise a bag a month = Rs 19.18/quintal/month
    assert r["used"]["rent"]["inr_per_quintal_month"] == 19.18 and r["used"]["rent"]["source"].startswith(
        "https://"
    )
    assert r["used"]["interest"]["pct_per_year"] == 7.0  # KCC (PIB)
    assert r["sell_now_total"] == 32450
    m3 = next(m for m in r["months"] if m["h"] == 3)
    # 3204 - 19.18 x 3 - 3245 x (1 + 0.07 / 12 x 3) = -155.33 a quintal; x 10 quintals
    assert m3["gain_total_typical"] == -1553 and m3["stored_total_typical"] == 30897
    assert m3["stored_total_bad"] == 28097 and m3["interest_total"] == 568  # 32,450 x 7% x 3/12
    assert r["main_h"] == 3 and r["verdict"] == "does_not_pay" and m3["research"] is True
    assert r["excluded"] == ["trip", "loss", "sale_costs"]  # never assumed; named in the answer


def test_plan_rejects_choices_that_do_not_fit(monkeypatch):
    _release(monkeypatch, paddy=PADDY, ragi={**PADDY, "kn": "ರಾಗಿ"})
    _today(monkeypatch, date(2026, 12, 1))
    c = _client()
    base = {"crop": "paddy", "quantity": 10, "money": "own", "cash": "six"}
    assert c.post("/storage/plan", json={**base, "place": "home", "money": "nwr"}).status_code == 422
    assert c.post("/storage/plan", json={**base, "place": "private"}).status_code == 422  # rent needed
    assert (
        c.post("/storage/plan", json={**base, "place": "cwc", "warehouse": "Tumkur"}).status_code == 422
    )  # bag
    ragi = {**base, "crop": "ragi", "place": "cwc", "warehouse": "Tumkur", "bag_kg": 50}
    assert c.post("/storage/plan", json=ragi).status_code == 422  # no published CWC rate for ragi
    assert c.post("/storage/plan", json={**base, "place": "home", "money": "rbi"}).status_code == 422
    assert c.post("/storage/plan", json={**base, "place": "home", "quantity": 0}).status_code == 422


def test_sourced_loss_only_where_it_was_measured(monkeypatch):
    onion = {**PADDY, "kn": "ಈರುಳ್ಳಿ", "msp": None}
    potato = {**PADDY, "kn": "ಆಲೂಗಡ್ಡೆ", "msp": None}
    _release(monkeypatch, onion=onion, potato=potato)
    _today(monkeypatch, date(2026, 12, 1))
    c = _client()
    base = {"quantity": 10, "money": "own", "cash": "six"}
    o = c.post("/storage/plan", json={**base, "crop": "onion", "place": "home"}).json()
    assert (
        o["used"]["loss"]["pct_per_month"] == 14.3 and "icar" in o["used"]["loss"]["source"]
    )  # ventilated shed
    p_home = c.post("/storage/plan", json={**base, "crop": "potato", "place": "home"}).json()
    assert "loss" in p_home["excluded"]  # the 0.67% figure is for a cold store, not for home
    cold = {**base, "crop": "potato", "place": "private", "rent": 100, "trip": 500}
    p_cold = c.post("/storage/plan", json=cold).json()
    assert p_cold["used"]["loss"]["pct_per_month"] == 0.67 and p_cold["excluded"] == ["sale_costs"]
    assert p_cold["trip_per_q"] == 50.0  # Rs 500 for 10 quintals


def test_cash_deadline_counts_from_today(monkeypatch):
    _release(monkeypatch, paddy=PADDY)
    c = _client()
    body = {"crop": "paddy", "quantity": 10, "place": "home", "money": "own", "cash": "three"}
    _today(monkeypatch, date(2026, 11, 23))  # the issue day: March starts in 98 days > 92
    early = c.post("/storage/plan", json=body).json()
    assert "cash_needed_sooner" in next(m for m in early["months"] if m["h"] == 3)["blocked"]
    assert early["main_h"] == 1
    _today(monkeypatch, date(2026, 12, 1))  # eight days later March starts in 90 days
    later = c.post("/storage/plan", json=body).json()
    assert next(m for m in later["months"] if m["h"] == 3)["blocked"] == [] and later["main_h"] == 3


def test_a_tripped_guard_gives_no_store_or_sell_call(monkeypatch):
    _release(monkeypatch, paddy={**PADDY, "guards": ["out_of_range"]})
    _today(monkeypatch, date(2026, 12, 1))
    c = _client()
    r = c.post(
        "/storage/plan",
        json={"crop": "paddy", "quantity": 10, "place": "home", "money": "own", "cash": "six"},
    ).json()
    assert r["verdict"] == "withheld"
    p = c.get("/storage/plain", params={"crop": "paddy", "lang": "en"}).json()
    assert p["guard_notes"] and "no store-or-sell call" in p["guard_notes"][0]


def test_own_price_gets_the_forecast_change(monkeypatch):
    _release(monkeypatch, paddy=PADDY)
    _today(monkeypatch, date(2026, 12, 1))
    body = {"crop": "paddy", "quantity": 10, "place": "home", "money": "own", "cash": "six", "offer": 3000}
    r = _client().post("/storage/plan", json=body).json()
    m3 = next(m for m in r["months"] if m["h"] == 3)
    assert r["sell_now_total"] == 30000 and r["price_source"] == "offer"
    assert m3["price_typical"] == pytest.approx(round(3000 * 3204 / 3245), abs=1)
