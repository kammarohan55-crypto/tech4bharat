"""Settings (.env) and assumptions (config/assumptions.yaml), with strict validation.

Golden rule 1: every number that isn't read from a dataset lives in `config/assumptions.yaml`
with a status and, where it's a fact about the world, a source and a year. This module:

* validates that file and fails loudly, listing every problem at once;
* exposes `get_assumption(path)`, which **raises** on a null value unless the caller explicitly
  passes a sensitivity value or is the backtest asking for an allowed `backtest_treatment`.
  It never substitutes a default.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, SecretStr, ValidationError, model_validator

# backend/maaru/config.py -> parents[2] is the repo root.
REPO_ROOT = Path(os.environ.get("MAARU_ROOT", Path(__file__).resolve().parents[2]))
ASSUMPTIONS_PATH = REPO_ROOT / "config" / "assumptions.yaml"
ENV_PATH = REPO_ROOT / ".env"
Provider = Literal["gemini", "sarvam"]
_NUMBERED_KEY = re.compile(r"(gemini|sarvam)_api_key_([1-9][0-9]*)")

Status = Literal["sourced", "sourced_stale", "field_pending", "to_verify", "design", "definition"]
Treatment = Literal["break_even", "excluded_cancels_in_comparison"]
OPEN_STATUSES = {"field_pending", "to_verify"}
SOURCED_STATUSES = {"sourced", "sourced_stale"}
SHAPE_KEYS = ("value", "values", "bands", "low")


# --------------------------------------------------------------------------------------
# Settings (.env)
# --------------------------------------------------------------------------------------


class Settings(BaseModel):
    """Values from `.env`. Secrets are SecretStr so they never appear in reprs or logs."""

    model_config = ConfigDict(frozen=True)

    data_gov_in_api_key: SecretStr | None = None
    data_gov_in_price_resource_id: str | None = None
    data_gov_in_history_resource_id: str | None = None
    llm_provider: str | None = None
    gemini_api_key: SecretStr | None = None
    gemini_extra_keys: tuple[SecretStr, ...] = ()
    llm_model: str | None = None
    sarvam_api_key: SecretStr | None = None
    sarvam_extra_keys: tuple[SecretStr, ...] = ()
    sarvam_stt_model: str | None = None
    sarvam_tts_model: str | None = None
    sarvam_tts_speaker: str | None = None
    osrm_base_url: str | None = None
    google_maps_api_key: SecretStr | None = None
    http_user_agent: str | None = None
    sentry_dsn: SecretStr | None = None
    ceda_api_key: SecretStr | None = None
    sentry_environment: str | None = None
    sentry_traces_sample_rate: float | None = None

    def provider_keys(self, provider: Provider) -> tuple[SecretStr, ...]:
        primary = getattr(self, f"{provider}_api_key")
        extras = getattr(self, f"{provider}_extra_keys")
        return tuple(dict.fromkeys(k for k in (primary, *extras) if k and k.get_secret_value()))

    def secret_presence(self) -> dict[str, bool]:
        """Which secrets are set (booleans only; never the values)."""
        return {
            "gemini_api_key": bool(self.provider_keys("gemini")),
            "sarvam_api_key": bool(self.provider_keys("sarvam")),
            **{
                name: bool(getattr(self, name) and getattr(self, name).get_secret_value())
                for name in (
                    "data_gov_in_api_key",
                    "google_maps_api_key",
                    "ceda_api_key",
                )
            },
        }


def load_settings(env_path: Path | None = None) -> Settings:
    """Read `.env` (then real environment variables, which win). Empty strings count as unset."""
    raw: dict[str, Any] = {}
    path = env_path or ENV_PATH
    if path.exists():
        raw.update({k.lower(): v for k, v in dotenv_values(path).items()})
    for name, value in os.environ.items():
        field = name.lower()
        if field in Settings.model_fields or _NUMBERED_KEY.fullmatch(field):
            raw[field] = value
    cleaned = {
        k: (v.strip() if isinstance(v, str) else v) for k, v in raw.items() if k in Settings.model_fields
    }
    cleaned = {k: v for k, v in cleaned.items() if v not in ("", None)}
    for provider in ("gemini", "sarvam"):
        slots = sorted(
            (int(match[2]), value.strip())
            for k, value in raw.items()
            if (match := _NUMBERED_KEY.fullmatch(k)) and match[1] == provider and value and value.strip()
        )
        cleaned[f"{provider}_extra_keys"] = tuple(value for _, value in slots)
    return Settings(**cleaned)


@lru_cache(maxsize=1)
def settings() -> Settings:
    return load_settings()


# --------------------------------------------------------------------------------------
# Assumptions (config/assumptions.yaml)
# --------------------------------------------------------------------------------------


class AssumptionsError(ValueError):
    """The assumptions file breaks the rules. The message lists every problem."""

    def __init__(self, problems: list[str], path: Path):
        self.problems = problems
        lines = "\n".join(f"  - {p}" for p in problems)
        super().__init__(f"{path} has {len(problems)} problem(s):\n{lines}")


class AssumptionMissing(LookupError):
    """A needed assumption has no value (field_pending / to_verify) and no explicit handling."""


class Band(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_km: float | None
    low: float
    high: float


class Entry(BaseModel):
    """One assumption. Extra keys (unit, note, use, paid_by, n, collected...) are allowed."""

    model_config = ConfigDict(extra="allow")

    status: Status
    value: Any = None
    values: list[Any] | dict[str, Any] | None = None
    bands: list[Band] | None = None
    low: float | None = None
    high: float | None = None
    source: str | None = None
    year: str | None = None
    note: str | None = None
    sensitivity: list[float] | None = None
    backtest_treatment: Treatment | None = None

    @model_validator(mode="after")
    def _rules(self) -> Entry:
        given = self.model_fields_set
        if not any(k in given for k in SHAPE_KEYS):
            raise ValueError("needs one of value | values | bands | low/high")
        if ("low" in given) != ("high" in given):
            raise ValueError("low and high must be given together")
        if self.status in SOURCED_STATUSES and not (self.source and self.year):
            raise ValueError(f"status {self.status} needs both a source and a year")
        if self.is_null and self.status not in OPEN_STATUSES:
            raise ValueError(f"null value is only allowed for field_pending / to_verify, not {self.status}")
        if not self.is_null and self.status in OPEN_STATUSES:
            raise ValueError(f"status {self.status} must have value: null (fill it and change the status)")
        if self.backtest_treatment and not self.is_null:
            raise ValueError("backtest_treatment only makes sense on a null (open) entry")
        return self

    @property
    def is_null(self) -> bool:
        return self.value is None and self.values is None and self.bands is None and self.low is None

    def resolved_value(self) -> Any:
        if self.value is not None:
            return self.value
        if self.values is not None:
            return self.values
        if self.bands is not None:
            return [b.model_dump() for b in self.bands]
        if self.low is not None:
            return {"low": self.low, "high": self.high}
        return None


@dataclass(frozen=True)
class Assumptions:
    path: Path
    entries: dict[str, Entry]  # dotted path -> entry

    def open_entries(self) -> dict[str, Entry]:
        return {p: e for p, e in self.entries.items() if e.is_null}

    def counts_by_status(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for e in self.entries.values():
            out[e.status] = out.get(e.status, 0) + 1
        return dict(sorted(out.items()))


def _walk(node: Any, path: str, entries: dict[str, Any], problems: list[str]) -> None:
    if isinstance(node, dict) and "status" in node:
        entries[path] = node
        return
    if isinstance(node, dict):
        if not node:
            problems.append(f"{path or '<root>'}: empty group")
        for key, child in node.items():
            _walk(child, f"{path}.{key}" if path else str(key), entries, problems)
        return
    problems.append(
        f"{path}: expected an entry with a status (or a group of entries), got {type(node).__name__}"
    )


def load_assumptions(path: Path | None = None) -> Assumptions:
    """Parse and validate. Raises AssumptionsError listing every problem found."""
    path = path or ASSUMPTIONS_PATH
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise AssumptionsError([f"YAML parse error: {exc}"], path) from exc
    if not isinstance(data, dict):
        raise AssumptionsError(["top level must be a mapping of groups"], path)

    raw_entries: dict[str, Any] = {}
    problems: list[str] = []
    _walk(data, "", raw_entries, problems)

    entries: dict[str, Entry] = {}
    for dotted, raw in raw_entries.items():
        try:
            entries[dotted] = Entry.model_validate(raw)
        except ValidationError as exc:
            for err in exc.errors():
                loc = ".".join(str(x) for x in err["loc"])
                where = f"{dotted}.{loc}" if loc else dotted
                problems.append(f"{where}: {err['msg'].removeprefix('Value error, ')}")
    if problems:
        raise AssumptionsError(problems, path)
    return Assumptions(path=path, entries=entries)


@lru_cache(maxsize=1)
def assumptions() -> Assumptions:
    return load_assumptions()


@dataclass(frozen=True)
class Resolved:
    """A value plus where it came from. `label` is set whenever the value is NOT an observed fact."""

    path: str
    value: Any
    status: str
    source: str | None
    label: str | None = None


def get_assumption(
    path: str,
    *,
    sensitivity: float | None = None,
    allow_treatment: bool = False,
    store: Assumptions | None = None,
) -> Resolved:
    """Look up an assumption by dotted path.

    * Known value -> returned as is (no label for sourced/definition; design values are labelled).
    * Null value + `sensitivity=x` -> x, labelled as a sensitivity value (never observed data).
    * Null value + `allow_treatment=True` + a `backtest_treatment` on the entry -> value None,
      labelled with the treatment; the caller must apply it (exclude, or run a break-even).
    * Null value otherwise -> AssumptionMissing. There is no default.
    """
    store = store or assumptions()
    entry = store.entries.get(path)
    if entry is None:
        raise KeyError(f"no assumption at '{path}'")

    if not entry.is_null:
        if sensitivity is not None:
            raise ValueError(f"'{path}' has a value; don't override it with a sensitivity value")
        label = "design choice" if entry.status == "design" else None
        if entry.status == "sourced_stale":
            label = f"stale source ({entry.year})"
        return Resolved(path, entry.resolved_value(), entry.status, entry.source, label)

    if sensitivity is not None:
        return Resolved(
            path, sensitivity, entry.status, entry.source, f"sensitivity value {sensitivity:g} (not observed)"
        )
    if allow_treatment and entry.backtest_treatment:
        return Resolved(path, None, entry.status, entry.source, entry.backtest_treatment)
    hint = f" Note: {entry.note}" if entry.note else ""
    raise AssumptionMissing(f"'{path}' is {entry.status} (value: null). Refusing to guess.{hint}")
