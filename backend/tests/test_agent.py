"""Scripted conversations through the agent graph. Villages/options here are TEST FIXTURES (no network)."""

from __future__ import annotations

import uuid

import pytest
from langgraph.types import Command

from maaru.agent import graph as G
from maaru.agent.options import explain

VILLAGE = {
    "village_id": "osm_node_fixture",
    "name": "FixtureHalli",
    "name_kn": None,
    "lat": 13.1,
    "lon": 78.1,
}
OPTS = {
    "crop": "Tomato",
    "village": "FixtureHalli",
    "fetched_at": "2026-11-07T10:00:00+00:00",
    "basis": "fixture",
    "options": [
        {"mandi": "FixtureA", "net_per_quintal": 1500.0, "price_date": "2026-11-07", "road_km": 30.0},
        {"mandi": "FixtureHome", "net_per_quintal": 1200.0, "price_date": "2026-11-07", "road_km": 8.0},
    ],
    "home": {"mandi": "FixtureHome", "net_per_quintal": 1200.0, "price_date": "2026-11-07", "road_km": 8.0},
    "skipped": [],
}


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    monkeypatch.setattr(G, "match_village", lambda name: {"match": VILLAGE, "candidates": []})
    monkeypatch.setattr(G, "options_for", lambda *a, **k: OPTS)
    monkeypatch.setattr(G, "AUDIT_DB", tmp_path / "audit.sqlite")
    monkeypatch.setattr(G, "audit", lambda *a, **k: None)
    G.GRAPH = G.build_graph(_saver(tmp_path))


def _saver(tmp_path):
    import sqlite3

    from langgraph.checkpoint.sqlite import SqliteSaver

    return SqliteSaver(sqlite3.connect(tmp_path / "cases.sqlite", check_same_thread=False))


def start():
    cfg = {"configurable": {"thread_id": f"t-{uuid.uuid4().hex[:6]}"}}
    G.GRAPH.invoke(
        {
            "case_id": cfg["configurable"]["thread_id"],
            "crop": "Tomato",
            "crates": 50,
            "commission_pct": 5,
        },
        cfg,
    )
    return cfg


def waiting(cfg):
    snap = G.GRAPH.get_state(cfg)
    return [i.value for t in snap.tasks for i in t.interrupts]


def test_happy_path_books_only_after_every_gate_and_booking_is_mock():
    cfg = start()
    assert waiting(cfg)[0]["gate"] == "consent"
    G.GRAPH.invoke(Command(resume={"consent": True, "village_name": "FixtureHalli"}), cfg)
    assert waiting(cfg)[0]["gate"] == "farmer_decides"
    G.GRAPH.invoke(Command(resume={"mandi": "FixtureA"}), cfg)
    assert waiting(cfg)[0]["gate"] == "money"
    assert not G.GRAPH.get_state(cfg).values.get("actions")  # nothing booked before the money gate
    G.GRAPH.invoke(Command(resume={"approve": True}), cfg)
    s = G.GRAPH.get_state(cfg).values
    assert s["status"] == "booked (MOCK)" and s["actions"][0]["mock"] is True
    assert [a["gate"] for a in s["approvals"]] == ["consent", "farmer_decides", "money"]


def test_no_consent_means_nothing_stored_or_decided():
    cfg = start()
    G.GRAPH.invoke(Command(resume={"consent": False}), cfg)
    s = G.GRAPH.get_state(cfg).values
    assert s["status"] == "ended: no consent" and "options" not in s and "village" not in s


def test_declining_the_money_gate_books_nothing():
    cfg = start()
    for ans in ({"consent": True, "village_name": "FixtureHalli"}, {"mandi": "FixtureA"}, {"approve": False}):
        G.GRAPH.invoke(Command(resume=ans), cfg)
    s = G.GRAPH.get_state(cfg).values
    assert s["status"] == "ended: booking declined" and not s.get("actions")


def test_decide_later_ends_without_action():
    cfg = start()
    G.GRAPH.invoke(Command(resume={"consent": True, "village_name": "FixtureHalli"}), cfg)
    G.GRAPH.invoke(Command(resume={"mandi": None}), cfg)
    assert G.GRAPH.get_state(cfg).values["status"] == "ended: decide later"


def test_explanation_numbers_equal_engine_output():
    txt = explain(OPTS)
    assert (
        "₹1500.0" in txt and "₹300.0" in txt
    )  # best net and the difference vs home, copied not computed by an LLM


def test_every_mock_is_labelled():
    from maaru.integrations import mocks

    for r in (
        mocks.book_transport("A", 1, "B", "2026-11-07"),
        mocks.reserve_warehouse("Onion", 1.0),
        mocks.draft_kcc_application(),
        mocks.draft_pledge_loan("Onion", 1.0),
        mocks.list_on_enam("Tomato", 1.0),
    ):
        assert r["mock"] is True and r["reference"].startswith("MOCK-")


def test_slot_extraction_validates_and_never_invents():
    import json as _json

    from maaru.llm.slots import extract, readback

    good = lambda t: _json.dumps(
        {"crop": "Tomato", "quantity": 50, "unit": "crates", "village": "FixtureHalli", "confidence": "high"}
    )  # noqa: E731
    s = extract("fixture", call=good)
    assert (s.crop, s.quantity, s.unit) == ("Tomato", 50.0, "crates")
    assert "50" in readback(s, "en")
    bad = lambda t: _json.dumps(
        {"crop": "Tomato", "quantity": -5, "confidence": "high"}
    )  # invalid -> retried, then low  # noqa: E731
    assert extract("fixture", call=bad).confidence == "low"
    empty = extract("fixture", call=lambda t: _json.dumps({"confidence": "high"}))
    assert "Please say" in readback(empty, "en")  # asks again instead of reading out guesses


def test_credit_options_show_only_sourced_numbers_and_verified_links():
    from maaru.agent.credit import credit_options

    c = credit_options("Onion")
    assert (
        c["trader_credit"]["monthly_cost_at_least_pct"] == 8.0
        and "lower bound" in c["trader_credit"]["label"]
    )
    # rates only as sourced (D87): KCC 7%, 4% if repaid on time (PIB); warehouse-receipt loan 7% (NABARD)
    assert c["kcc"]["rate"] == 7 and c["kcc"]["on_time_rate"] == 4 and c["kcc"]["rate_source"].startswith("https://")
    assert c["pledge_loan"]["guarantee_cover_pct"] == 85 and c["pledge_loan"]["rate"] == 7
    assert c["pledge_loan"]["on_time_rate"] is None  # 4% for warehouse-receipt loans is not confirmed: ask the bank
    assert "pledge_loan" not in credit_options("Tomato")  # tomato is not storable


def test_no_personal_data_in_the_case_before_consent():
    cfg = start()
    s = G.GRAPH.get_state(cfg).values
    assert "village_name" not in s and "owes_trader" not in s  # only crop/quantity/assumptions before consent


def test_intake_refuses_without_consent():
    from fastapi.testclient import TestClient

    from maaru.api.main import app

    r = TestClient(app).post("/intake/text", json={"text": "fixture", "lang": "en"})
    assert r.status_code == 403 and "consent" in r.json()["detail"]


def test_case_survives_restart(tmp_path):
    cfg = start()
    G.GRAPH.invoke(Command(resume={"consent": True, "village_name": "FixtureHalli"}), cfg)
    G.GRAPH = G.build_graph(_saver(tmp_path))  # new process: fresh graph, same SQLite file
    snap = G.GRAPH.get_state(cfg)
    assert snap.values["consent"] is True and snap.next  # still waiting at the farmer's decision
    G.GRAPH.invoke(Command(resume={"mandi": "FixtureA"}), cfg)
    assert G.GRAPH.get_state(cfg).next  # moved on to the money gate


# ---- F17 store-or-sell branch (release below is a TEST FIXTURE) ----
REL = {
    "issued_at": "2026-11-26T00:00:00+00:00",
    "crops": {
        "paddy": {
            "base_price": 2400.0,
            "slices": {"1": "enabled", "3": "research"},
            "guards": [],
            "windows": [
                {
                    "h": 1,
                    "days_to_window": 30,
                    "window_start": "2026-12-28",
                    "window_end": "2027-01-24",
                    "p10": 2600.0,
                    "p50": 2700.0,
                    "p90": 2800.0,
                },
                {
                    "h": 3,
                    "days_to_window": 92,
                    "window_start": "2027-03-01",
                    "window_end": "2027-03-28",
                    "p10": 2500.0,
                    "p50": 2800.0,
                    "p90": 3000.0,
                },
            ],
        }
    },
}
COSTS = {
    "commission_pct": 0,
    "rent": 10,
    "loss_pct": 0,
    "interest_pct": 0,
    "quantity": 20,
    "store_place": "home",
}


def start_store(storage, monkeypatch):
    import json

    from maaru.holdsell import advice

    monkeypatch.setattr(advice, "release", lambda: json.loads(json.dumps(REL)))
    cfg = {"configurable": {"thread_id": f"s-{uuid.uuid4().hex[:6]}"}}
    G.GRAPH.invoke(
        {
            "case_id": cfg["configurable"]["thread_id"],
            "crop": "Paddy(Dhan)(Common)",
            "crates": 0,
            "commission_pct": 5,
            "intent": "store",
            "storage": storage,
        },
        cfg,
    )
    G.GRAPH.invoke(Command(resume={"consent": True, "village_name": "FixtureHalli"}), cfg)
    return cfg


def test_store_branch_reserves_only_after_choice_and_money_gate(monkeypatch):
    cfg = start_store(COSTS, monkeypatch)
    w = waiting(cfg)[0]
    assert w["gate"] == "farmer_decides_storage" and w["state"] == "HOLD"
    assert "₹190" in w["explanation"]  # P10 gain 2600 - 2400 - 10 = 190, copied from the engine
    assert not G.GRAPH.get_state(cfg).values.get("actions")
    G.GRAPH.invoke(Command(resume={"action": "store", "h": 1}), cfg)
    assert waiting(cfg)[0]["gate"] == "money"
    assert not G.GRAPH.get_state(cfg).values.get("actions")  # nothing reserved before the money gate
    G.GRAPH.invoke(Command(resume={"approve": True}), cfg)
    s = G.GRAPH.get_state(cfg).values
    assert s["status"] == "storage reserved (MOCK)" and s["actions"][0]["mock"] is True
    assert [a["gate"] for a in s["approvals"]] == ["consent", "farmer_decides_storage", "money"]


def test_store_branch_offers_pledge_draft_when_cash_is_needed_first(monkeypatch):
    cfg = start_store({**COSTS, "cash_need_days": 10}, monkeypatch)
    assert waiting(cfg)[0]["state"] == "UNCERTAIN"  # cash needed before every window: no HOLD call
    G.GRAPH.invoke(Command(resume={"action": "store", "h": 1}), cfg)  # the farmer may still choose to store
    G.GRAPH.invoke(Command(resume={"approve": True}), cfg)
    assert "pledge loan" in waiting(cfg)[0]["ask"]
    G.GRAPH.invoke(Command(resume={"approve": True}), cfg)
    s = G.GRAPH.get_state(cfg).values
    assert len(s["actions"]) == 2  # warehouse reservation + pledge-loan draft
    assert all(a["mock"] for a in s["actions"])


def test_store_branch_missing_costs_and_sell_now_end_without_actions(monkeypatch):
    cfg = start_store({"quantity": 20}, monkeypatch)
    w = waiting(cfg)[0]
    assert w["state"] == "NEEDS_COSTS" and all(x["gain_p10"] is None for x in w["windows"])
    G.GRAPH.invoke(Command(resume={"action": "sell_now"}), cfg)
    s = G.GRAPH.get_state(cfg).values
    assert s["status"].startswith("ended: sell now") and not s.get("actions")


def test_research_window_cannot_be_reserved_by_direct_resume(monkeypatch):
    cfg = start_store(COSTS, monkeypatch)
    assert waiting(cfg)[0]["reservable_horizons"] == [1]
    G.GRAPH.invoke(Command(resume={"action": "store", "h": 3}), cfg)
    snap = G.GRAPH.get_state(cfg)
    assert not snap.next and not snap.values.get("actions")


def test_storage_http_case_sends_costs_only_after_consent(monkeypatch):
    from fastapi.testclient import TestClient

    from maaru.api.main import app
    from maaru.holdsell import advice

    monkeypatch.setattr(advice, "release", lambda: REL)
    client = TestClient(app)
    assert (
        client.post("/cases", json={"intent": "store", "crop": "paddy", "storage": COSTS}).status_code == 422
    )
    assert (
        client.post(
            "/cases",
            json={
                "crop": "Tomato",
                "intent": "sell",
                "crates": 2,
                "commission_pct": 5,
                "storage": COSTS,
            },
        ).status_code
        == 422
    )
    case = client.post("/cases", json={"intent": "store", "crop": "paddy", "lang": "kn"}).json()
    assert case["waiting_for"]["gate"] == "consent" and not case["state"].get("storage")
    url = f"/cases/{case['case_id']}/resume"
    assert client.post(url, json={"consent": False, "storage": COSTS}).status_code == 422
    assert client.post(url, json={"consent": True, "storage": {"quantity": -1}}).status_code == 422
    gate = client.post(url, json={"consent": True, "storage": COSTS}).json()["waiting_for"]
    assert gate["gate"] == "farmer_decides_storage" and gate["reservable_horizons"] == [1]
    funding = client.post(url, json={"action": "store", "h": 1}).json()
    assert funding["waiting_for"]["kind"] == "warehouse_reservation" and not funding["state"].get("actions")
    assert client.post(url, json={"approve": True}).status_code == 422
    declined = client.post(url, json={"approve": False, "gate_id": funding["waiting_for"]["gate_id"]}).json()
    assert not declined["state"].get("actions") and not declined["waiting_for"]


def test_live_switch_overrides_manual_release_and_pending_reservation(monkeypatch, tmp_path):
    from maaru.holdsell import advice

    monkeypatch.setattr(advice, "REPORTS", tmp_path)
    cfg = start_store(COSTS, monkeypatch)
    G.GRAPH.invoke(Command(resume={"action": "store", "h": 1}), cfg)
    assert waiting(cfg)[0]["gate"] == "money"
    (tmp_path / "live").mkdir()
    (tmp_path / "live/2026-11-30.scores.json").write_text('{"slices":{"paddy/1":{"disabled":true}}}')
    assert advice.outlook("paddy")["slices"]["1"] == "research"
    G.GRAPH.invoke(Command(resume={"approve": True}), cfg)
    s = G.GRAPH.get_state(cfg).values
    assert s["status"] == "ended: storage outlook changed" and not s.get("actions")


def test_http_retry_does_not_approve_next_financial_action(monkeypatch):
    from fastapi.testclient import TestClient

    from maaru.api.main import app
    from maaru.holdsell import advice

    monkeypatch.setattr(advice, "release", lambda: REL)
    client = TestClient(app)
    case = client.post("/cases", json={"intent": "store", "crop": "paddy"}).json()
    url = f"/cases/{case['case_id']}/resume"
    client.post(url, json={"consent": True, "storage": {**COSTS, "cash_need_days": 1}})
    money = client.post(url, json={"action": "store", "h": 1}).json()["waiting_for"]
    approved = {"approve": True, "gate_id": money["gate_id"]}
    pledge = client.post(url, json=approved).json()
    assert pledge["waiting_for"]["kind"] == "pledge_loan_draft"
    retry = client.post(url, json=approved).json()
    assert (
        retry["waiting_for"] == pledge["waiting_for"]
        and retry["state"]["actions"] == pledge["state"]["actions"]
    )
    done = client.post(url, json={"gate_id": pledge["waiting_for"]["gate_id"], "approve": False}).json()
    assert [a["kind"] for a in done["state"]["actions"]] == ["warehouse_booking"]


def test_live_sell_case_never_uses_the_stale_transport_bands():
    """D82: the café form sends no multiplier. Without a vehicle cost the advice says transport is left out;
    an old-style multiplier is refused instead of being silently applied."""
    from fastapi.testclient import TestClient

    from maaru.api.main import app

    client = TestClient(app)
    base = {"crop": "Tomato", "intent": "sell", "crates": 20, "commission_pct": 5, "lang": "en"}
    assert client.post("/cases", json={**base, "transport_multiplier": 1}).status_code == 422
    bad = {"amount": 18, "basis": "per_km", "crates_per_trip": 100}  # one way or both ways not said
    assert client.post("/cases", json={**base, "transport": bad}).status_code == 422
    case = client.post("/cases", json=base)
    assert case.status_code == 200 and case.json()["waiting_for"]["gate"] == "consent"


def test_voice_knows_every_where_to_sell_crop_and_keeps_the_bag_weight():
    """3 Dec 2026: "I have brinjal" was asked again (only 4 crops were allowed) and "50 kg each" was dropped."""
    import json as _json

    from maaru.llm.slots import SCHEMA, extract, readback

    assert {"Brinjal", "Ragi(Finger Millet)", "Tomato"} <= set(SCHEMA["properties"]["crop"]["enum"])
    said = {"crop": "Brinjal", "quantity": 10, "unit": "bags", "kg_per_bag": 50, "village": "Kolar", "confidence": "high"}
    s = extract("fixture", call=lambda t: _json.dumps(said))
    assert (s.crop, s.kg_per_bag) == ("Brinjal", 50.0)
    assert "50 kg each" in readback(s, "en") and "ಬದನೆಕಾಯಿ" in readback(s, "kn")
    cow = extract("fixture", call=lambda t: _json.dumps({**said, "crop": "Cow"}))
    assert cow.crop is None and cow.confidence == "low"  # not produce: never accepted
