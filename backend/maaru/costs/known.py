"""What is officially known about each cost a farmer can enter (D83).

A read-only view of config/assumptions.yaml. For every cost field the app asks for, it returns either a cited
value (with its source, the source's date and whether it is old) or None when no official figure exists. The
app shows this beside the field with a "use this" button. The farmer's own number always wins, and nothing is
filled in or applied without the farmer choosing it (golden rules 1 and 6).
"""

from __future__ import annotations

from typing import Any

from maaru.config import assumptions

# Farmer-facing names of the sources the hints cite, keyed by the source URL in assumptions.yaml.
# `dated` is the short date shown next to the value (the full provenance stays in assumptions.yaml).
SOURCES: dict[str, dict[str, str]] = {
    "https://www.uasbangalore.edu.in/images/2019-4th-Issue/13.pdf": {
        "en": "UAS Bangalore study of Kolar APMC",
        "kn": "ಯುಎಎಸ್ ಬೆಂಗಳೂರು ಅಧ್ಯಯನ (ಕೋಲಾರ ಎಪಿಎಂಸಿ)",
        "dated": "2015-16",
    },
    "https://icar.org.in/en/node/4701": {
        "en": "ICAR onion storage trials",
        "kn": "ಐಸಿಎಆರ್ ಈರುಳ್ಳಿ ಸಂಗ್ರಹ ಪರೀಕ್ಷೆ",
        "dated": "ICAR-DOGR",
    },
    "https://doi.org/10.1111/j.1745-4530.2005.00031.x": {
        "en": "Published potato storage study",
        "kn": "ಆಲೂಗಡ್ಡೆ ಸಂಗ್ರಹ ಅಧ್ಯಯನ",
        "dated": "2005",
    },
    "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2131989": {
        "en": "Government of India (PIB), Kisan Credit Card loans",
        "kn": "ಭಾರತ ಸರ್ಕಾರ (ಪಿಐಬಿ), ಕಿಸಾನ್ ಕ್ರೆಡಿಟ್ ಕಾರ್ಡ್ ಸಾಲ",
        "dated": "2025-26",
    },
    "https://cewacor.nic.in/Docs/REVISEDstorageTARIFFFY2627.pdf": {
        "en": "Central Warehousing Corporation tariff",
        "kn": "ಕೇಂದ್ರ ಉಗ್ರಾಣ ನಿಗಮದ ದರ ಪಟ್ಟಿ",
        "dated": "2026-27",
    },
    "https://cewacor.nic.in/Docs/Warehouse_wise_tariff2425.pdf": {
        "en": "Central Warehousing Corporation tariff",
        "kn": "ಕೇಂದ್ರ ಉಗ್ರಾಣ ನಿಗಮದ ದರ ಪಟ್ಟಿ",
        "dated": "2024-25",
    },
}

SELL = {  # café sale (tomato): field -> (assumption path, unit)
    "commission_pct": ("mandi_charges.commission_agent_pct_of_gross", "pct_of_sale"),
    "crate_hire": ("handling.crate_hire_inr_per_crate", "inr_per_crate"),
    "hamali": ("handling.hamali_inr_per_crate", "inr_per_crate"),
    "transit_loss_pct": ("transit_loss.tomato_pct_of_gross_by_band", "pct_of_sale"),
}
STORE = {  # Store tab: field -> (assumption path, unit); rent comes from the CWC tariff lookup
    "commission": ("mandi_charges.commission_agent_pct_of_gross", "pct_of_sale"),
    "interest": ("credit.kcc_interest_annual_pct", "pct_per_year"),
}
CWC_CROPS = {"paddy", "maize", "wheat"}  # crops in storage.cwc_bag_tariff_fy2026_27


def _hint(path: str, unit: str) -> dict[str, Any]:
    e = assumptions().entries.get(path)
    if e is None:
        return {"value": None, "unit": unit, "status": "missing", "source": None, "source_name": None}
    value = None if e.is_null or isinstance(e.resolved_value(), (dict, list)) else e.resolved_value()
    src = SOURCES.get(e.source or "")
    out: dict[str, Any] = {
        "value": value,
        "unit": unit,
        "status": e.status,
        "old": e.status == "sourced_stale",  # shown as "old figure": the farmer should check today's charge
        "source": e.source,
        "source_name": {"en": src["en"], "kn": src["kn"]} if src else None,
        "dated": src["dated"] if src else e.year,
    }
    extra = e.model_extra or {}
    if "prompt_repayment_pct" in extra:
        out["on_time_value"] = extra["prompt_repayment_pct"]
    return out


def known_costs(flow: str, crop: str | None = None) -> dict[str, Any]:
    """flow 'sell' (café sale) or 'store' (Store tab, `crop` = storage crop key)."""
    if flow == "sell":
        from maaru.geo.route import hire_estimate

        h = hire_estimate(0)
        hire = {k: h[k] for k in ("per_km_low", "per_km_high", "base_low", "base_high", "sources")}
        return {"flow": "sell", "fields": {k: _hint(*v) for k, v in SELL.items()}, "mini_truck_hire": hire}
    if flow != "store":
        raise ValueError("flow must be 'sell' or 'store'")
    fields = {k: _hint(*v) for k, v in STORE.items()}
    from maaru.data.crops import storage_crops

    entry = next((c for c in storage_crops() if c["key"] == crop), None)
    loss_path = (entry or {}).get("storage_loss")
    none = {"value": None, "unit": "pct_per_month", "status": "missing", "source": None, "source_name": None}
    fields["loss"] = _hint(loss_path, "pct_per_month") if loss_path else none
    cwc = _hint("storage.cwc_bag_tariff_fy2026_27", "inr_per_quintal_month")
    rebate = _hint("storage.farmer_rebate_pct", "pct")
    fields["rent"] = {
        **cwc,
        "value": None,  # depends on bag size and warehouse: looked up, never one number
        "lookup": "cwc" if crop in CWC_CROPS else None,
        "farmer_rebate_pct": rebate["value"],
        "farmer_rebate_dated": rebate["dated"],
    }
    return {"flow": "store", "crop": crop, "fields": fields}
