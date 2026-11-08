"""Debt-aware credit options (F6) for a farmer who owes a trader. Numbers only from assumptions.yaml; a rate that
is not verified (KCC, pledge-loan interest) is never shown as a number — the farmer is pointed to the official
page instead. Links come only from the verified schemes directory (F13)."""

from __future__ import annotations

from maaru.config import assumptions, get_assumption
from maaru.data.crops import load_crops
from maaru.schemes import directory


def credit_options(crop: str) -> dict:
    links = {s["id"]: s["url"] for s in directory()["schemes"]}
    trader = get_assumption("trader_credit.implied_monthly_cost_of_ca_credit")
    out = {
        "trader_credit": {
            "monthly_cost_at_least_pct": round(float(trader.value) * 100, 1),
            "label": f"lower bound; {trader.label} (Kolar study)",
        },
        "kcc": {
            "rate": None,
            "why_no_rate": "KCC interest after subvention is not yet verified from the RBI circular (to_verify)",
            "official_page": links.get("kcc"),
            "how": "apply at your bank; the café advisor can help with documents",
        },
    }
    storable = {c["name"] for c in load_crops()["advisory_crops"] if c.get("storable")}
    if crop in storable:
        cover = get_assumption("pledge_loan.cgs_npf_guarantee_cover_small_marginal_pct")
        out["pledge_loan"] = {
            "guarantee_cover_pct": cover.value,
            "applies_to": "loans up to the CGS-NPF small/marginal limit (see source)",
            "source": cover.source,
            "rate": None,
            "why_no_rate": assumptions().entries["pledge_loan.interest_rate_annual_pct"].note,
            "official_page": links.get("wdra"),
        }
    return out
