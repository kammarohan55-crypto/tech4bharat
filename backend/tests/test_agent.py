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
            "transport_multiplier": 1.0,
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
    assert c["kcc"]["rate"] is None and "not yet verified" in c["kcc"]["why_no_rate"]  # never a guessed rate
    assert c["pledge_loan"]["guarantee_cover_pct"] == 85 and c["pledge_loan"]["rate"] is None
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
                {"h": 1, "days_to_window": 30, "window_start": "2026-12-28", "window_end": "2027-01-24",
                 "p10": 2600.0, "p50": 2700.0, "p90": 2800.0},
                {"h": 3, "days_to_window": 92, "window_start": "2027-03-01", "window_end": "2027-03-28",
                 "p10": 2500.0, "p50": 2800.0, "p90": 3000.0},
            ],
        }
    },
}
COSTS = {"commission_pct": 0, "rent": 10, "loss_pct": 0, "interest_pct": 0, "quantity": 20}


def start_store(storage, monkeypatch):
    import json

    from maaru.holdsell import advice

    monkeypatch.setattr(advice, "release", lambda: json.loads(json.dumps(REL)))
    cfg = {"configurable": {"thread_id": f"s-{uuid.uuid4().hex[:6]}"}}
    G.GRAPH.invoke(
        {"case_id": cfg["configurable"]["thread_id"], "crop": "Paddy(Dhan)(Common)", "crates": 0,
         "commission_pct": 5, "transport_multiplier": 1.0, "intent": "store", "storage": storage},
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
