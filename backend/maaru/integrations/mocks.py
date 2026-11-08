"""MOCK integrations (golden rule 3). None of these partners has an open sandbox we can rely on, so every
response says `"mock": true` and the UI shows a MOCK badge. Nothing here moves money or shares data."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

MOCKS = [
    "transport_booking",
    "warehouse_booking",
    "kcc_application_draft",
    "pledge_loan_draft",
    "enam_listing",
]


def _resp(kind: str, **details) -> dict:
    return {"mock": True, "kind": kind, "reference": f"MOCK-{uuid.uuid4().hex[:8].upper()}",
            "created_at": datetime.now(UTC).isoformat(timespec="seconds"), "details": details,
            "note": "Simulated for the prototype. No real booking, payment or application was made."}  # fmt: skip


def book_transport(mandi: str, crates: int, pickup_village: str, sell_date: str) -> dict:
    return _resp(
        "transport_booking", mandi=mandi, crates=crates, pickup_village=pickup_village, sell_date=sell_date
    )


def reserve_warehouse(crop: str, quintals: float) -> dict:
    return _resp("warehouse_booking", crop=crop, quintals=quintals)


def draft_kcc_application(bank_hint: str | None = None) -> dict:
    return _resp(
        "kcc_application_draft", bank_hint=bank_hint, apply_at="your bank (official KCC page in Schemes)"
    )


def draft_pledge_loan(crop: str, quintals: float) -> dict:
    return _resp("pledge_loan_draft", crop=crop, quintals=quintals)


def list_on_enam(crop: str, quantity: float) -> dict:
    return _resp("enam_listing", crop=crop, quantity=quantity)
