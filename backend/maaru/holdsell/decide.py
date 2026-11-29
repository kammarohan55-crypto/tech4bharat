"""Store-or-sell economics and decision rule (F17 protocol §7, D72). Deterministic; the LLM never touches it.

Per starting quintal, for a hold of k months with sale-price quantile Q_k:
  net_now = ref x (1 - c)
  net_k   = Q_k x (1 - c) x (1 - loss)^k - rent x k - fixed    (weight/quality loss, rent, commission,
                                                                  one-time charge paid in full for any hold)
  G_k     = net_k - net_now x (1 + i x k)                       (i = monthly cost of money for that scenario)
G_k rises with Q_k, so price quantiles map exactly onto gain quantiles.
States (only slices that passed the pre-registered gates count, protocol section 6-8):
  WITHHELD      a guard tripped (out-of-range features, policy shock): no advice either way;
  RESEARCH_ONLY no horizon of this crop passed the gates: price view only, no store or sell call;
  HOLD          best enabled window by P10 gain > 0 (ties -> earlier), not blocked by cash need/paid storage;
  SELL_NOW      P50 gain < 0 at every enabled horizon;
  UNCERTAIN     otherwise.
Break-even rent is always reported.
Transport and hamali are equal now and later at the same mandi, so they are excluded (labelled).
Storage limits (protocol v3 section 7, optional; config/storage_crops.yaml via holdsell.storage_rules)
block windows:
  beyond_safe_storage  h > max_hold_months (the crop's safe storage period in its storage form);
  not_storable_now     the issue month is outside safe_issue_months and h > off_season_max_hold_months
                       (e.g. kharif onion, which stores for about a month only).
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass, field

BEYOND_SAFE_STORAGE = "beyond_safe_storage"
NOT_STORABLE_NOW = "not_storable_now"


@dataclass(frozen=True)
class Costs:
    commission: float  # share of gross, e.g. 0.05
    loss_per_month: float  # weight + quality loss share per month
    rent_per_month: float  # Rs per quintal per month
    interest_per_month: float  # cost of money per month (scenario: own funds 0, pledge loan, trader credit)
    labels: tuple[str, ...] = field(default=())
    fixed_per_q: float = 0.0  # one-time storage charge, Rs per quintal, paid in full whatever the hold length
    paid_months: float | None = None  # months the one-time charge covers; longer holds are blocked


def net_now(ref: float, c: Costs) -> float:
    return ref * (1 - c.commission)


def gain(q_price: float, ref: float, k_months: float, c: Costs) -> float:
    later = (
        q_price * (1 - c.commission) * (1 - c.loss_per_month) ** k_months
        - c.rent_per_month * k_months
        - c.fixed_per_q
    )
    return later - net_now(ref, c) * (1 + c.interest_per_month * k_months)


def break_even_rent(q_price: float, ref: float, k_months: float, c: Costs) -> float:
    """Rent (Rs/q/month) at which the gain for this price quantile is exactly zero."""
    if k_months <= 0:
        raise ValueError("k_months must be > 0")
    gross = q_price * (1 - c.commission) * (1 - c.loss_per_month) ** k_months
    return (gross - c.fixed_per_q - net_now(ref, c) * (1 + c.interest_per_month * k_months)) / k_months


def _check_storage_args(
    max_hold_months: float | None,
    safe_issue_months: Collection[int] | None,
    issue_month: int | None,
    off_season_max_hold_months: float,
) -> None:
    if max_hold_months is not None and max_hold_months < 0:
        raise ValueError("max_hold_months must be >= 0")
    if off_season_max_hold_months < 0:
        raise ValueError("off_season_max_hold_months must be >= 0")
    if safe_issue_months is not None:
        if issue_month is None:
            raise ValueError("safe_issue_months needs issue_month")
        if not all(1 <= m <= 12 for m in safe_issue_months):
            raise ValueError("safe_issue_months must be months 1-12")
    if issue_month is not None and not 1 <= issue_month <= 12:
        raise ValueError("issue_month must be 1-12")


def storage_blocks(
    k_months: float,
    *,
    max_hold_months: float | None = None,
    safe_issue_months: Collection[int] | None = None,
    issue_month: int | None = None,
    off_season_max_hold_months: float = 0.0,
) -> list[str]:
    """Reason codes for which a hold of k_months issued in issue_month is physically not advisable
    ([] = allowed). With no limits given nothing is blocked."""
    _check_storage_args(max_hold_months, safe_issue_months, issue_month, off_season_max_hold_months)
    out = []
    if max_hold_months is not None and k_months > max_hold_months:
        out.append(BEYOND_SAFE_STORAGE)
    if safe_issue_months is not None and issue_month not in safe_issue_months:
        if k_months > off_season_max_hold_months:
            out.append(NOT_STORABLE_NOW)
    return out


def decide(
    ref: float,
    windows: list[dict],
    c: Costs,
    *,
    slice_enabled: dict[int, bool],
    cash_need_days: int | None = None,
    guards: tuple[str, ...] = (),
    max_hold_months: float | None = None,
    safe_issue_months: Collection[int] | None = None,
    issue_month: int | None = None,
    off_season_max_hold_months: float = 0.0,
) -> dict:
    """windows: [{"h": months, "days_to_window": int, "p10": Rs/q, "p50": Rs/q, "p90": Rs/q}, ...].
    Optional storage limits (see the module docstring; StorageRule.limits(issue_month) builds them) block
    windows with beyond_safe_storage / not_storable_now. Without them the result is exactly the v2 rule.
    Returns the state, the chosen window (if any) and per-window gains and break-even rents."""
    _check_storage_args(max_hold_months, safe_issue_months, issue_month, off_season_max_hold_months)
    rows = []
    for w in sorted(windows, key=lambda x: x["h"]):
        k = w["h"]
        g = {q: gain(w[q], ref, k, c) for q in ("p10", "p50", "p90")}
        blocked = []
        if not slice_enabled.get(k, False):
            blocked.append("slice_not_enabled")
        if cash_need_days is not None and w["days_to_window"] > cash_need_days:
            blocked.append("cash_needed_sooner")
        if c.paid_months is not None and k > c.paid_months:
            blocked.append("beyond_paid_storage")
        blocked += storage_blocks(
            k,
            max_hold_months=max_hold_months,
            safe_issue_months=safe_issue_months,
            issue_month=issue_month,
            off_season_max_hold_months=off_season_max_hold_months,
        )
        blocked += list(guards)
        rows.append(
            {
                **w,
                "gain_p10": g["p10"],
                "gain_p50": g["p50"],
                "gain_p90": g["p90"],
                "break_even_rent_p10": break_even_rent(w["p10"], ref, k, c),
                "break_even_rent_p50": break_even_rent(w["p50"], ref, k, c),
                "blocked": blocked,
            }
        )
    enabled = [r for r in rows if slice_enabled.get(r["h"], False)]
    eligible = [r for r in enabled if not r["blocked"] and r["gain_p10"] > 0]
    best = None
    if guards:
        state = "WITHHELD"
    elif not enabled:
        state = "RESEARCH_ONLY"
    elif eligible:
        best = max(eligible, key=lambda r: (r["gain_p10"], -r["h"]))  # largest P10 gain; ties -> earlier
        state = "HOLD"
    elif all(r["gain_p50"] < 0 for r in enabled):
        state = "SELL_NOW"
    else:
        state = "UNCERTAIN"
    return {
        "state": state,
        "net_now": net_now(ref, c),
        "chosen": best,
        "windows": rows,
        "excluded_costs": ["transport and hamali to the mandi when you sell (the same now or later)"],
        "cost_labels": list(c.labels),
    }
