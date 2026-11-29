"""Case flow (F7) as a LangGraph with interrupt() gates (golden rule 6: the farmer decides).

consent (GATE: personal data) -> locate (village; asks if ambiguous) -> decide (live options) ->
choose (GATE: farmer decides) -> act (GATE: money, per booking; MOCK integrations) -> END.
Store-or-sell branch (F17, intent "store", storable crops): locate -> storage (published release + deterministic
advice) -> storage_choose (GATE: farmer decides store / sell now / later) -> storage_act (GATE: money, MOCK
warehouse reservation; a second GATE for a MOCK pledge-loan draft when cash is needed sooner) -> END.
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
    transport: dict | None  # the farmer's own vehicle charge (D82); None = not included, labelled
    sell_costs: dict | None  # the farmer's own crate hire / hamali / transit loss (D83); None = left out, named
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
    intent: str  # "sell" (default) or "store" (F17)
    storage: dict | None  # farmer's store-or-sell inputs (StorageCostsIn), units as entered
    storage_advice: dict
    storage_choice: dict | None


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
    ok = ans.get("consent") is True
    audit(s["case_id"], "consent", "approved" if ok else "declined")
    out: Case = {"consent": ok, "status": "consented" if ok else "ended: no consent",
                 "approvals": [{"gate": "consent", "approved": ok}]}  # fmt: skip
    if ok:  # personal data enters the case only after consent
        out["village_name"] = str(ans.get("village_name") or "")
        out["owes_trader"] = ans.get("owes_trader")
        if s.get("intent") == "store" and "storage" in ans:
            out["storage"] = ans["storage"]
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
    o = options_for(s["crop"], s["village"], s.get("commission_pct"), transport=s.get("transport"),
                    costs=s.get("sell_costs"))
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


def _storage_key(crop: str) -> str | None:
    from maaru.data.crops import storage_crop_aliases, storage_crops

    keys = {c["key"] for c in storage_crops() if c.get("advise")}
    k = crop.strip().lower()
    k = k if k in keys else storage_crop_aliases().get(k)
    return k if k in keys else None


def storage_node(s: Case) -> Case:
    from maaru.holdsell.advice import NoRelease, advise, outlook
    from maaru.holdsell.advice import explain as explain_storage

    key = _storage_key(s["crop"])
    if key is None:
        audit(s["case_id"], "storage", "not_storable", {"crop": s["crop"]})
        return {"status": "ended: not a storable crop in F17"}
    try:
        adv = advise(outlook(key), **(s.get("storage") or {}))
    except NoRelease:
        audit(s["case_id"], "storage", "no_release")
        return {"status": "ended: no store-or-sell outlook published"}
    except ValueError as exc:
        audit(s["case_id"], "storage", "bad_input", {"error": str(exc)})
        return {"status": f"ended: {exc}"}
    audit(s["case_id"], "storage", "advice", {"state": adv["state"], "issued_at": adv["issued_at"]})
    return {"storage_advice": adv, "explanation": explain_storage(adv, s.get("lang", "en"))}


def storage_choose_node(s: Case) -> Case:
    adv = s["storage_advice"]
    # Cash timing alone allows the farmer to request a separately approved pledge draft.
    reservable = {w["h"] for w in adv["windows"] if not set(w["blocked"]) - {"cash_needed_sooner"}}
    if not adv.get("quantity_q") or adv.get("missing_costs") or adv["state"] in {"RESEARCH_ONLY", "WITHHELD"}:
        reservable.clear()
    ans = interrupt(
        {
            "gate": "farmer_decides_storage",
            "explanation": s["explanation"],
            "state": adv["state"],
            "windows": [
                {k: w.get(k) for k in ("h", "window_start", "window_end", "gain_p10", "gain_p50", "blocked")}
                for w in adv["windows"]
            ],
            "choices": (["store"] if reservable else []) + ["sell_now", "later"],
            "reservable_horizons": sorted(reservable),
        }
    )
    action = ans.get("action")
    h = ans.get("h")
    window = next((w for w in adv["windows"] if w["h"] == h), None) if action == "store" else None
    choice = {"action": action, "h": h, "matches_advice": bool(adv.get("chosen") and adv["chosen"]["h"] == h)}
    audit(s["case_id"], "storage_choose", action or "later", {"h": h})
    approvals = s.get("approvals", []) + [{"gate": "farmer_decides_storage", **choice}]
    if action == "store" and window is not None and h in reservable:
        return {"storage_choice": choice, "approvals": approvals, "status": "chosen: store"}
    if action == "sell_now":
        return {
            "storage_choice": choice,
            "approvals": approvals,
            "status": "ended: sell now (see the Prices tab)",
        }
    return {"storage_choice": None, "approvals": approvals, "status": "ended: decide later"}


def _storage_still_available(s: Case) -> bool:
    from maaru.holdsell.advice import NoRelease, outlook

    previous = s["storage_advice"]
    try:
        current = outlook(previous["crop"])
    except NoRelease:
        return False
    return (
        current["issued_at"] == previous["issued_at"]
        and not current.get("guards")
        and current["slices"].get(str(s["storage_choice"]["h"])) == "enabled"
    )


def storage_act_node(s: Case) -> Case:
    adv, ch = s["storage_advice"], s["storage_choice"]
    qty = adv.get("quantity_q")
    if not qty:
        return {"status": "ended: quantity needed to reserve storage"}
    if not _storage_still_available(s):
        return {"status": "ended: storage outlook changed"}
    ans = interrupt(
        {
            "gate": "money",
            "kind": "warehouse_reservation",
            "quantity_q": qty,
            "crop": adv["crop"],
            "ask": f"Reserve warehouse space for {qty:g} quintals of {adv['crop']}? (MOCK)",
        }
    )
    approvals = s.get("approvals", []) + [
        {"gate": "money", "action": "warehouse_reservation", "approved": ans.get("approve") is True}
    ]
    if ans.get("approve") is not True:
        audit(s["case_id"], "storage_act", "declined")
        return {"approvals": approvals, "status": "ended: reservation declined"}
    if not _storage_still_available(s):
        return {"approvals": approvals, "status": "ended: storage outlook changed"}
    actions = s.get("actions", []) + [mocks.reserve_warehouse(adv["crop"], qty)]
    audit(s["case_id"], "storage_act", "mock_reservation", {"mock": True, "h": ch["h"]})
    return {"approvals": approvals, "actions": actions, "status": "storage reserved (MOCK)"}


def _needs_pledge(s: Case) -> bool:
    if s.get("status") != "storage reserved (MOCK)":
        return False
    cash = (s.get("storage") or {}).get("cash_need_days")
    window = next(w for w in s["storage_advice"]["windows"] if w["h"] == s["storage_choice"]["h"])
    return cash is not None and window["days_to_window"] > cash


def storage_pledge_node(s: Case) -> Case:
    adv = s["storage_advice"]
    if not _storage_still_available(s):
        return {"status": "ended: storage outlook changed"}
    ans = interrupt(
        {
            "gate": "money",
            "kind": "pledge_loan_draft",
            "crop": adv["crop"],
            "ask": f"Draft a pledge loan on the stored {adv['crop']}? (MOCK, nothing is submitted)",
        }
    )
    ok = ans.get("approve") is True
    approvals = s["approvals"] + [{"gate": "money", "action": "pledge_loan_draft", "approved": ok}]
    actions = list(s["actions"])
    if ok:
        actions.append(mocks.draft_pledge_loan(adv["crop"], adv["quantity_q"]))
        audit(s["case_id"], "storage_pledge", "mock_pledge_draft", {"mock": True})
    return {"approvals": approvals, "actions": actions}


CASES_DB = REPO_ROOT / "data" / "interim" / "cases.sqlite"


def build_graph(checkpointer=None):
    """`checkpointer=None` -> persistent SQLite case memory; pass InMemorySaver() in tests."""
    if checkpointer is None:
        CASES_DB.parent.mkdir(parents=True, exist_ok=True)
        checkpointer = SqliteSaver(sqlite3.connect(CASES_DB, check_same_thread=False))
    g = StateGraph(Case)
    for name, fn in (("consent", consent_node), ("locate", locate_node), ("decide", decide_node),
                     ("choose", choose_node), ("act", act_node), ("storage", storage_node),
                     ("storage_choose", storage_choose_node), ("storage_act", storage_act_node)):  # fmt: skip
        g.add_node(name, fn)
    g.add_node("storage_pledge", storage_pledge_node)
    g.add_edge(START, "consent")
    g.add_conditional_edges(
        "consent",
        lambda s: (
            END
            if not s.get("consent")
            else "storage"
            if s.get("intent") == "store" and not s.get("village_name")
            else "locate"
        ),
    )
    g.add_conditional_edges(
        "locate",
        lambda s: END if not s.get("village") else "storage" if s.get("intent") == "store" else "decide",
    )
    g.add_conditional_edges("storage", lambda s: "storage_choose" if s.get("storage_advice") else END)
    g.add_conditional_edges(
        "storage_choose",
        lambda s: (
            "storage_act" if s.get("storage_choice") and s["storage_choice"].get("action") == "store" else END
        ),
    )
    g.add_conditional_edges("storage_act", lambda s: "storage_pledge" if _needs_pledge(s) else END)
    g.add_edge("storage_pledge", END)
    g.add_edge("decide", "choose")
    g.add_conditional_edges("choose", lambda s: "act" if s.get("choice") else END)
    g.add_edge("act", END)
    return g.compile(checkpointer=checkpointer)


GRAPH = build_graph()
