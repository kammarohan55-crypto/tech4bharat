"""Case flow (F7) as a LangGraph with interrupt() gates (golden rule 6: the farmer decides).

consent (GATE: personal data) -> locate (village; asks if ambiguous) -> decide (live options) ->
choose (GATE: farmer decides) -> act (GATE: money, per booking; MOCK integrations) -> END.
Nothing is stored before consent; nothing is booked without an approval record; every node writes a PII-free
audit entry. Case memory is persisted with LangGraph's SQLite checkpointer
(data/interim/cases.sqlite, git-ignored) so a case survives a server restart; the audit log is a separate SQLite table.
Nothing personal is in a case before the consent gate (village and debt answer arrive with the consent answer).
"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from typing import Any, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from maaru.agent.options import explain, match_village, options_for
from maaru.config import REPO_ROOT
from maaru.integrations import mocks

AUDIT_DB = REPO_ROOT / "data" / "interim" / "agent_audit.sqlite"


class Case(TypedDict, total=False):
    case_id: str
    crop: str
    crates: int
    village_name: str
    commission_pct: float
    transport_multiplier: float
    lang: str
    owes_trader: bool | None
    consent: bool
    village: dict
    options: dict
    explanation: str
    choice: dict | None
    approvals: list
    actions: list
    status: str


def audit(case_id: str, node: str, event: str, payload: Any = None, db=AUDIT_DB) -> None:
    db.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db) as con:
        con.execute(
            "create table if not exists audit (case_id text, ts text, node text, event text, payload text)"
        )
        con.execute("insert into audit values (?,?,?,?,?)", (case_id, datetime.now(UTC).isoformat(timespec="seconds"),
                                                            node, event, json.dumps(payload, ensure_ascii=False, default=str)))  # fmt: skip


def consent_node(s: Case) -> Case:
    ans = interrupt({"gate": "consent", "ask": "May Maaru-Mitra store your crop, quantity and village to advise you? "
                     "Nothing is shared without asking again."})  # fmt: skip
    ok = bool(ans.get("consent"))
    audit(s["case_id"], "consent", "approved" if ok else "declined")
    out: Case = {"consent": ok, "status": "consented" if ok else "ended: no consent",
                 "approvals": [{"gate": "consent", "approved": ok}]}  # fmt: skip
    if ok:  # personal data enters the case only after consent
        out["village_name"] = str(ans.get("village_name") or "")
        out["owes_trader"] = ans.get("owes_trader")
    return out


def locate_node(s: Case) -> Case:
    m = match_village(s["village_name"])
    village = m["match"]
    if village is None:
        if not m["candidates"]:
            audit(s["case_id"], "locate", "not_found")
            return {"status": "ended: village not found (hand off to café operator)"}
        ans = interrupt({"gate": "pick_village", "candidates": [c["name"] for c in m["candidates"]]})
        village = m["candidates"][int(ans["index"])]
    audit(s["case_id"], "locate", "matched", {"village_id": village["village_id"]})
    return {"village": village}


def decide_node(s: Case) -> Case:
    o = options_for(s["crop"], s["village"], s["commission_pct"], s["transport_multiplier"])
    if s.get("owes_trader"):
        from maaru.agent.credit import credit_options

        o["credit"] = credit_options(s["crop"])
    audit(s["case_id"], "decide", "options", {"n": len(o["options"]), "fetched_at": o["fetched_at"]})
    return {"options": o, "explanation": explain(o, s.get("lang", "en"))}


def choose_node(s: Case) -> Case:
    ans = interrupt(
        {"gate": "farmer_decides", "explanation": s["explanation"], "options": s["options"]["options"]}
    )
    pick = ans.get("mandi")
    choice = next((o for o in s["options"]["options"] if o["mandi"] == pick), None)
    audit(s["case_id"], "choose", "chosen" if choice else "decide_later", {"mandi": pick})
    return {"choice": choice, "approvals": s.get("approvals", []) + [{"gate": "farmer_decides", "mandi": pick}],
            "status": "chosen" if choice else "ended: decide later"}  # fmt: skip


def act_node(s: Case) -> Case:
    c = s["choice"]
    ans = interrupt(
        {"gate": "money", "ask": f"Book transport to {c['mandi']} for {s['crates']} crates? (MOCK)"}
    )
    approvals = s.get("approvals", []) + [
        {"gate": "money", "action": "transport_booking", "approved": bool(ans.get("approve"))}
    ]
    if not ans.get("approve"):
        audit(s["case_id"], "act", "declined")
        return {"approvals": approvals, "status": "ended: booking declined"}
    booking = mocks.book_transport(c["mandi"], s["crates"], s["village"]["name"], c["price_date"])
    audit(s["case_id"], "act", "mock_booking", {"reference": booking["reference"], "mock": True})
    return {"approvals": approvals, "actions": s.get("actions", []) + [booking], "status": "booked (MOCK)"}


CASES_DB = REPO_ROOT / "data" / "interim" / "cases.sqlite"


def build_graph(checkpointer=None):
    """`checkpointer=None` -> persistent SQLite case memory; pass InMemorySaver() in tests."""
    if checkpointer is None:
        CASES_DB.parent.mkdir(parents=True, exist_ok=True)
        checkpointer = SqliteSaver(sqlite3.connect(CASES_DB, check_same_thread=False))
    g = StateGraph(Case)
    for name, fn in (("consent", consent_node), ("locate", locate_node), ("decide", decide_node),
                     ("choose", choose_node), ("act", act_node)):  # fmt: skip
        g.add_node(name, fn)
    g.add_edge(START, "consent")
    g.add_conditional_edges("consent", lambda s: "locate" if s.get("consent") else END)
    g.add_conditional_edges("locate", lambda s: "decide" if s.get("village") else END)
    g.add_edge("decide", "choose")
    g.add_conditional_edges("choose", lambda s: "act" if s.get("choice") else END)
    g.add_edge("act", END)
    return g.compile(checkpointer=checkpointer)


GRAPH = build_graph()
