"""F2 net-price cost model: what a farmer takes home per quintal (SPEC §4 F2).

Every input comes from config/assumptions.yaml via `get_assumption`. Unknown values are never defaulted:
* a null with a sensitivity grid (commission) must be given explicitly in the Scenario, on that grid;
* a null with `backtest_treatment` (hamali, transit loss) may be excluded, and the result is LABELLED
  ("before hamali", "before transit loss") so it can't be shown as a full net; once field data fills
  them, the real values are always deducted;
* a null with neither (onion transport, storage, solo transport) makes the function refuse.
Transport, in order (D82): the farmer's own entered cost > current field quotes (D61) > in live advice
(`live=True`) nothing: transport is EXCLUDED and labelled "before transport (not entered)". Only the
research backtest uses the stale band rates, scaled by a multiplier on the declared grid
(transport.multiplier_sensitivity).
Unit conversions happen only in maaru.costs.units.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from maaru.config import AssumptionMissing, assumptions, get_assumption
from maaru.costs.units import crates_per_quintal
from maaru.data.crops import load_crops


@dataclass(frozen=True)
class Scenario:
    transport_multiplier: float | None = None  # backtest only: scales the stale band rates
    commission_pct: float | None = None  # backtest: grid sensitivity value; live: farmer's own % (D83)
    transit_loss_pct: float | None = None  # None -> excluded (break-even), labelled; live: farmer's %
    transport_per_crate: float | None = None  # the farmer's own cost to THIS mandi, Rs/crate (D82)
    transport_label: str | None = None  # how the farmer stated it, e.g. "your Rs 18/km, one way"
    live: bool = False  # live farmer advice: never fall back to the stale band rates
    crate_hire_per_crate: float | None = None  # live: the farmer's own crate hire (0 = own crates) (D83)
    hamali_per_crate: float | None = None  # live: the farmer's own loading/unloading charge (D83)


@dataclass
class NetResult:
    crop: str
    gross_per_quintal: float
    net_per_quintal: float
    components: dict[str, float]
    labels: list[str] = field(default_factory=list)

    @property
    def is_full_net(self) -> bool:
        """False if anything was excluded; such a number must carry its labels wherever it's shown."""
        return not any(lbl.startswith("before ") for lbl in self.labels)


def transport_band(road_km: float) -> dict:
    for b in get_assumption("transport.per_crate_bands_inr").value:
        if b["max_km"] is None or road_km <= b["max_km"]:
            return b
    raise ValueError("no transport band covers this distance")  # pragma: no cover (last band is open)


def field_transport(road_km: float, crop: str) -> dict | None:
    """Current ₹/crate from field quotes in this distance band (D61), or None (keep the 2015-16 band)."""
    from maaru.costs.field_quotes import band_quotes

    bands = get_assumption("transport.per_crate_bands_inr").value
    lo = 0.0
    for b in bands:
        hi = float("inf") if b["max_km"] is None else float(b["max_km"])
        if road_km <= hi:
            return band_quotes(hi, lo, crop)
        lo = hi
    return None


def _entry(path: str):
    return assumptions().entries[path]


def net_per_quintal(
    crop: str, gross: float, road_km: float, scenario: Scenario, days_held: int = 0
) -> NetResult:
    if gross <= 0 or road_km < 0:
        raise ValueError("gross must be > 0 and road_km >= 0")
    storable = {c["name"] for c in load_crops()["advisory_crops"] if c.get("storable")}
    if days_held and crop not in storable:
        raise ValueError(f"{crop} is treated as non-storable; days_held must be 0")
    labels: list[str] = []

    def note(r):
        if r.label and r.label not in labels:
            labels.append(r.label)
        return r

    grid = get_assumption("transport.multiplier_sensitivity").value
    if scenario.transport_multiplier is not None and scenario.transport_multiplier not in grid:
        raise ValueError(f"transport_multiplier must be one of {grid} (declared grid)")
    bands_year = _entry("transport.per_crate_bands_inr").year

    comm_path = "mandi_charges.commission_agent_pct_of_gross"
    comm_grid = _entry(comm_path).sensitivity
    for name, v in (
        ("commission_pct", scenario.commission_pct),
        ("transit_loss_pct", scenario.transit_loss_pct),
        ("crate_hire_per_crate", scenario.crate_hire_per_crate),
        ("hamali_per_crate", scenario.hamali_per_crate),
    ):
        if v is not None and v < 0:
            raise ValueError(f"{name} must be >= 0")
    if scenario.live:  # D83: the farmer's own number, or left out and labelled; never the grid or a default
        if scenario.commission_pct is None:
            commission = 0.0
            labels.append("before commission (not entered)")
        else:
            commission = gross * float(scenario.commission_pct) / 100
            labels.append(f"commission: your {scenario.commission_pct:g}%")
    elif _entry(comm_path).is_null and scenario.commission_pct is not None and comm_grid:
        if scenario.commission_pct not in comm_grid:
            raise ValueError(f"commission_pct must be one of {comm_grid} (declared grid)")
    if not scenario.live:
        if _entry(comm_path).is_null:
            comm = note(get_assumption(comm_path, sensitivity=scenario.commission_pct))
        else:
            comm = note(get_assumption(comm_path))
        commission = gross * float(comm.value) / 100

    if crop != "Tomato":
        # Only tomato has sourced per-crate transport and crate weight; other crops need their own
        # sourced costs (e.g. transport.onion_per_quintal_inr is field_pending) -> refuse, don't guess.
        raise AssumptionMissing(f"no sourced transport/handling costs for {crop} yet (see assumptions.yaml)")

    band = transport_band(road_km)
    tl_path = "transit_loss.tomato_pct_of_gross_by_band"
    if scenario.live and scenario.transit_loss_pct is not None:
        transit = gross * float(scenario.transit_loss_pct) / 100
        labels.append(f"transit loss: your {scenario.transit_loss_pct:g}%")
    elif not _entry(tl_path).is_null:
        r = note(
            get_assumption(tl_path)
        )  # real field value: always used (dict keyed by band max_km, or one value)
        pct = r.value[band["max_km"]] if isinstance(r.value, dict) else float(r.value)
        transit = gross * float(pct) / 100
    elif scenario.live:
        transit = 0.0
        labels.append("before transit loss (not entered)")
    elif scenario.transit_loss_pct is None:
        get_assumption(tl_path, allow_treatment=True)  # raises if the treatment is removed
        transit = 0.0
        labels.append("before transit loss (break-even mode)")
    else:
        transit = (
            gross * float(note(get_assumption(tl_path, sensitivity=scenario.transit_loss_pct)).value) / 100
        )

    crates_per_q, crate_label = crates_per_quintal(crop)
    if crate_label and crate_label not in labels:
        labels.append(crate_label)
    fq = field_transport(road_km, crop)
    if scenario.transport_per_crate is not None:  # the farmer's own cost always wins (D82)
        if scenario.transport_per_crate < 0:
            raise ValueError("transport_per_crate must be >= 0")
        per_crate_transport = float(scenario.transport_per_crate)
        labels.append(scenario.transport_label or "transport: your cost")
    elif fq:  # current real quotes; the multiplier grid only scales the stale bands
        per_crate_transport = fq["median"]
        labels.append(fq["label"])
    elif scenario.live:  # live advice never uses the stale rates: leave transport out, say so
        per_crate_transport = 0.0
        labels.append("before transport (not entered)")
    else:
        if scenario.transport_multiplier is None:
            raise ValueError("transport_multiplier is required for the stale band rates (backtest)")
        labels.append(f"transport × {scenario.transport_multiplier:g} on band rates ({bands_year})")
        note(get_assumption("transport.per_crate_bands_inr"))
        per_crate_transport = (band["low"] + band["high"]) / 2 * scenario.transport_multiplier  # midpoint
    if scenario.live:  # D83: the 2015-16 Rs 2 is a hint shown to the farmer, never applied silently
        if scenario.crate_hire_per_crate is None:
            crate_hire = 0.0
            labels.append("before crate hire (not entered)")
        else:
            crate_hire = float(scenario.crate_hire_per_crate)
            labels.append(f"crate hire: your Rs {scenario.crate_hire_per_crate:g}/crate")
    else:
        crate_hire = float(note(get_assumption("handling.crate_hire_inr_per_crate")).value)
    if scenario.live and scenario.hamali_per_crate is not None:
        hamali = float(scenario.hamali_per_crate)
        labels.append(f"hamali: your Rs {scenario.hamali_per_crate:g}/crate")
    elif _entry("handling.hamali_inr_per_crate").is_null:
        get_assumption(
            "handling.hamali_inr_per_crate", allow_treatment=True
        )  # raises if the treatment is removed
        hamali = 0.0
        labels.append("before hamali")
    else:
        hamali = float(note(get_assumption("handling.hamali_inr_per_crate")).value)

    components = {
        "commission": round(commission, 2),
        "transit_loss": round(transit, 2),
        "transport": round(crates_per_q * per_crate_transport, 2),
        "crate_hire": round(crates_per_q * crate_hire, 2),
        "hamali": round(crates_per_q * hamali, 2),
    }
    return NetResult(
        crop, gross, round(gross - sum(components.values()), 2), components, _merge_stale(labels)
    )


def _merge_stale(labels: list[str]) -> list[str]:
    """Several assumptions share one old source; show one 'stale source' label listing each source once."""
    stale = [lbl[len("stale source (") : -1] for lbl in labels if lbl.startswith("stale source (")]
    if len(stale) < 2:
        return labels
    keep = [
        s for s in stale if not any(s != o and s in o for o in stale)
    ]  # drop ones contained in a longer one
    rest = [lbl for lbl in labels if not lbl.startswith("stale source (")]
    return rest + [f"stale source ({'; '.join(dict.fromkeys(keep))})"]
