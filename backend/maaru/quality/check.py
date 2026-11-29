"""One photo check for every crop (D84).

The farmer takes one photo. With consent, the prebuilt vision model (Gemini) fills the strict
visible-condition form for any fruit or vegetable, plus a few short phrases naming what it SAW (the
evidence behind its answer).
Deterministic code turns the form into advice (`vision.advice`). For tomato, the on-server MobileNetV2 model
also gives the USDA colour stage, and the measured ripening table gives days until fully red. Without
consent the photo never leaves the server, so only the tomato check can run.

Numbers never come from the vision model: how long a crop keeps comes from sourced config
(config/storage_crops.yaml, config/assumptions.yaml), and how reliable the check is comes from the measured
run in reports/quality/<run>_vision/.
"""

from __future__ import annotations

import json
import re

from maaru.config import REPO_ROOT, assumptions

# vision-model produce name -> storage crop key (config/storage_crops.yaml) with a sourced keeping limit
KEEP_KEYS = {"onion": "onion", "potato": "potato"}
# crops in the measured spot check (reports/quality/<run>_vision/answers.json, vision_check.EXPECTED)
SPOT_CHECKED = {"onion", "potato", "beans", "brinjal"}
_DIGITS = re.compile(r"[0-9೦-೯]")


def clean_evidence(items: list[str] | None, limit: int = 3) -> list[str]:
    """Keep at most `limit` short phrases; drop any with a digit (golden rule 5: no model-made numbers)."""
    out = []
    for s in items or []:
        s = " ".join(str(s).split())[:120]
        if s and not _DIGITS.search(s):
            out.append(s)
    return out[:limit]


def keeping(produce: str | None) -> dict | None:
    """Sourced keeping limit and monthly loss for a crop, or None when no sourced figure exists."""
    key = KEEP_KEYS.get(produce or "")
    if not key:
        return None
    from maaru.data.crops import storage_crops

    c = next(x for x in storage_crops() if x["key"] == key)
    loss = assumptions().entries.get(c.get("storage_loss") or "")
    return {
        "crop": key,
        "storage_form": c.get("storage_form"),
        "max_hold_months": c.get("max_hold_months"),
        "max_hold_status": c.get("max_hold_status"),
        "max_hold_source": c.get("max_hold_source"),
        "safe_months": c.get("safe_issue_months"),  # onion: only bulbs harvested for these months keep long
        "off_season_max_hold_months": c.get("off_season_max_hold_months"),
        "loss_pct_per_month": None if loss is None or loss.is_null else loss.value,
        "loss_source": None if loss is None else loss.source,
    }


def reliability(produce: str | None) -> dict | None:
    """Measured accuracy for this kind of crop, from the latest vision check run (never the model's claim)."""
    q = REPO_ROOT / "reports" / "quality"
    latest = q / "LATEST_VISION"
    if not latest.exists():
        return None
    run = latest.read_text(encoding="utf-8").strip()
    m = json.loads((q / run / "metrics.json").read_text(encoding="utf-8"))
    level = (
        "measured" if produce == "tomato" else "spot_checked" if produce in SPOT_CHECKED else "not_measured"
    )
    return {
        "run": m["run_id"],
        "level": level,
        "tomato_ai": m["tomato_vs_hand_labels"]["gemini"],
        "tomato_on_server": m["tomato_vs_hand_labels"]["mobilenet_f15"],
        "spot_check": m["commons_spot_check"],
        "spot_check_crops": sorted(SPOT_CHECKED),
    }
