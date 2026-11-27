"""F17 v3 per-crop storage limits and losses (protocol section 7).

Limits live in config/storage_crops.yaml (storage_form, max_hold_months with its own status and source,
optional safe_issue_months / off_season_max_hold_months). Losses live in config/assumptions.yaml
`storage_loss.<crop>` (pct_per_month), pointed to by the crop's `storage_loss`. Nothing here invents a value:
a loss that is not sourced returns None and the caller falls back to the design cost grid
(gates.central_costs), as in v2.
"""

from __future__ import annotations

from dataclasses import dataclass

from maaru.config import SOURCED_STATUSES, Assumptions, assumptions
from maaru.data.crops import storage_crops
from maaru.holdsell.decide import storage_blocks

FORMS = ("warehouse", "cold_store", "ventilated_shed", "home_bags")
LIMIT_STATUSES = ("sourced", "design")
LOSS_UNIT = "pct_per_month"
LOSS_STATUSES = ("sourced", "sourced_stale", "design", "field_pending")
GRID_LOSS_PATH = "storage_advisor.cost_grid"


@dataclass(frozen=True)
class StorageRule:
    crop: str
    storage_form: str
    max_hold_months: float
    max_hold_status: str
    max_hold_source: str
    storage_loss: str  # dotted path in assumptions.yaml
    safe_issue_months: tuple[int, ...] | None = None
    off_season_max_hold_months: float = 0.0

    def limits(self, issue_month: int) -> dict:
        """Keyword arguments for decide.decide() / decide.storage_blocks() for an issue in this month."""
        return {
            "max_hold_months": self.max_hold_months,
            "safe_issue_months": self.safe_issue_months,
            "issue_month": issue_month,
            "off_season_max_hold_months": self.off_season_max_hold_months,
        }

    def blocks(self, h: float, issue_month: int) -> list[str]:
        """Reason codes that block a hold of h months issued in issue_month ([] = allowed)."""
        return storage_blocks(h, **self.limits(issue_month))


@dataclass(frozen=True)
class SourcedLoss:
    crop: str
    pct_per_month: float
    status: str
    source: str
    path: str


def _is_number(x) -> bool:
    return isinstance(x, int | float) and not isinstance(x, bool)


def validate_storage_rules(crops: list[dict] | None = None, store: Assumptions | None = None) -> list[str]:
    """Every problem with the storage fields of advisable crops (empty list = valid)."""
    crops = storage_crops() if crops is None else crops
    store = store or assumptions()
    grid = store.entries.get(GRID_LOSS_PATH)
    grid_loss = (grid.resolved_value() or {}).get("loss_pct_per_month") if grid else None
    problems: list[str] = []
    for c in crops:
        if not c.get("advise"):
            continue
        k = c["key"]

        def bad(msg: str, k=k) -> None:
            problems.append(f"{k}: {msg}")

        form = c.get("storage_form")
        if form not in FORMS:
            bad(f"storage_form {form!r} is not one of {FORMS}")
        mh = c.get("max_hold_months")
        if not (_is_number(mh) and float(mh) > 0):
            bad(f"max_hold_months must be a number > 0, got {mh!r}")
        if c.get("max_hold_status") not in LIMIT_STATUSES:
            bad(f"max_hold_status must be one of {LIMIT_STATUSES}, got {c.get('max_hold_status')!r}")
        if not str(c.get("max_hold_source") or "").startswith("http"):
            bad("max_hold_source must be a URL")
        safe = c.get("safe_issue_months")
        if safe is not None:
            ok = isinstance(safe, list) and safe and all(isinstance(m, int) and 1 <= m <= 12 for m in safe)
            if not ok or len(set(safe)) != len(safe):
                bad(f"safe_issue_months must be a non-empty list of distinct months 1-12, got {safe!r}")
        off = c.get("off_season_max_hold_months")
        if off is not None:
            if safe is None:
                bad("off_season_max_hold_months needs safe_issue_months")
            if not (_is_number(off) and 0 <= float(off) <= (float(mh) if _is_number(mh) else float("inf"))):
                bad(f"off_season_max_hold_months must be a number in [0, max_hold_months], got {off!r}")
        path = c.get("storage_loss")
        entry = store.entries.get(path) if path else None
        if entry is None:
            bad(f"storage_loss {path!r} is not an entry in assumptions.yaml")
            continue
        extra = entry.model_extra or {}
        if extra.get("unit") != LOSS_UNIT:
            bad(f"{path}: unit must be {LOSS_UNIT}")
        if entry.status not in LOSS_STATUSES:
            bad(f"{path}: status {entry.status} is not one of {LOSS_STATUSES}")
        if entry.value is not None and (not _is_number(entry.value) or not 0 <= entry.value < 100):
            bad(f"{path}: value must be a percentage in [0, 100)")
        if extra.get("storage_form") not in (None, form):
            bad(f"{path}: storage_form {extra.get('storage_form')!r} differs from the crop's {form!r}")
        if entry.is_null and grid_loss is not None and entry.sensitivity != grid_loss:
            bad(f"{path}: open entry must carry sensitivity {grid_loss} ({GRID_LOSS_PATH} loss values)")
    return problems


def storage_rules(
    crops: list[dict] | None = None, store: Assumptions | None = None
) -> dict[str, StorageRule]:
    """crop key -> StorageRule for every advisable crop. Raises ValueError listing every problem."""
    crops = storage_crops() if crops is None else crops
    problems = validate_storage_rules(crops, store)
    if problems:
        raise ValueError("storage rules invalid:\n  - " + "\n  - ".join(problems))
    out = {}
    for c in crops:
        if not c.get("advise"):
            continue
        safe = c.get("safe_issue_months")
        out[c["key"]] = StorageRule(
            crop=c["key"],
            storage_form=c["storage_form"],
            max_hold_months=float(c["max_hold_months"]),
            max_hold_status=c["max_hold_status"],
            max_hold_source=c["max_hold_source"],
            storage_loss=c["storage_loss"],
            safe_issue_months=tuple(safe) if safe is not None else None,
            off_season_max_hold_months=float(c.get("off_season_max_hold_months") or 0.0),
        )
    return out


def sourced_loss(
    crop: str, crops: list[dict] | None = None, store: Assumptions | None = None
) -> SourcedLoss | None:
    """The crop's storage loss if it is sourced (status sourced / sourced_stale with a value), else None."""
    crops = storage_crops() if crops is None else crops
    store = store or assumptions()
    reg = {c["key"]: c for c in crops}
    path = reg.get(crop, {}).get("storage_loss")
    entry = store.entries.get(path) if path else None
    if path is None or entry is None or entry.status not in SOURCED_STATUSES or entry.value is None:
        return None
    return SourcedLoss(crop, float(entry.value), entry.status, entry.source or "", str(path))
