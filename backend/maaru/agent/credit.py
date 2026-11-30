"""Debt-aware credit options (F6) for a farmer who owes a trader. Numbers only from assumptions.yaml, each with its
source; a rate that is not verified is never shown as a number (the farmer is pointed to the official page instead).
Links come only from the verified schemes directory (F13)."""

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
        "kcc": _rate("credit.kcc_interest_annual_pct") | {
            "official_page": links.get("kcc"),
            "how": "apply at your bank; your Raitha Samparka Kendra can help with documents",
        },
    }
    storable = {c["name"] for c in load_crops()["advisory_crops"] if c.get("storable")}
    if crop in storable:
        cover = get_assumption("pledge_loan.cgs_npf_guarantee_cover_small_marginal_pct")
        out["pledge_loan"] = {
            "guarantee_cover_pct": cover.value,
            "applies_to": "loans up to the CGS-NPF small/marginal limit (see source)",
            "source": cover.source,
            **_rate("pledge_loan.interest_rate_annual_pct"),
            "official_page": links.get("wdra"),
        }
    return out


def _rate(path: str) -> dict:
    """A sourced interest rate with its source and the prompt-repayment rate where one is sourced; else None + why."""
    e = assumptions().entries[path]
    if e.is_null:
        return {"rate": None, "why_no_rate": e.note}
    extra = e.model_extra or {}
    return {"rate": e.value, "on_time_rate": extra.get("prompt_repayment_pct"), "rate_source": e.source,
            "rate_year": e.year}  # fmt: skip
