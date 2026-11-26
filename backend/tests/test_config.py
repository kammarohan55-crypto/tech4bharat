"""Assumptions validation and get_assumption().

All YAML written in this file is a TEST FIXTURE, not project data.
"""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from maaru.config import (
    AssumptionMissing,
    AssumptionsError,
    get_assumption,
    load_assumptions,
    load_settings,
)


def write(tmp_path: Path, body: str) -> Path:
    p = tmp_path / "assumptions.yaml"
    p.write_text("# TEST FIXTURE\n" + textwrap.dedent(body), encoding="utf-8")
    return p


GOOD = """
units:
  kg_per_quintal: {value: 100, status: definition}
costs:
  stale_thing: {value: 2, status: sourced_stale, source: "https://example.org/x.pdf", year: "2016"}
  pending_thing: {value: null, status: field_pending, note: "collect in field", sensitivity: [0, 5]}
  treated_thing: {value: null, status: field_pending, backtest_treatment: excluded_cancels_in_comparison}
  design_thing: {values: [0, 1], status: design}
  range_thing: {low: 0.5, high: 1.5, status: sourced, source: "https://example.org", year: "2026"}
"""


# -- the real file -----------------------------------------------------------------------


def test_real_assumptions_file_is_valid():
    store = load_assumptions()
    assert len(store.entries) >= 40
    assert all(e.status for e in store.entries.values())


def test_real_file_open_entries_are_all_null_and_open_status():
    store = load_assumptions()
    for path, entry in store.open_entries().items():
        assert entry.status in {"field_pending", "to_verify"}, path


# -- broken files fail loudly, listing every problem ----------------------------------------


@pytest.mark.parametrize(
    "body, expected",
    [
        ("a:\n  x: {value: 1, status: sourced, source: 'https://e.org'}\n", "needs both a source and a year"),
        ("a:\n  x: {value: null, status: design}\n", "null value is only allowed"),
        ("a:\n  x: {status: design, note: 'no value key'}\n", "needs one of value"),
        ("a:\n  x: {value: 1, status: guessed}\n", "status"),
        ("a:\n  x: {value: 3, status: field_pending}\n", "must have value: null"),
        ("a:\n  x: {low: 1, status: design}\n", "low and high must be given together"),
        (
            "a:\n  x: {value: null, status: field_pending, backtest_treatment: default_to_zero}\n",
            "backtest_treatment",
        ),
        ("a:\n  x: 42\n", "expected an entry with a status"),
        ("a: [unclosed\n", "YAML parse error"),
    ],
)
def test_broken_file_fails_loudly(tmp_path, body, expected):
    with pytest.raises(AssumptionsError) as exc:
        load_assumptions(write(tmp_path, body))
    assert expected in str(exc.value)


def test_all_problems_reported_at_once(tmp_path):
    body = """
    a:
      one: {value: 1, status: sourced}
      two: {value: null, status: design}
    """
    with pytest.raises(AssumptionsError) as exc:
        load_assumptions(write(tmp_path, body))
    assert len(exc.value.problems) == 2
    assert "a.one" in str(exc.value) and "a.two" in str(exc.value)


# -- get_assumption never defaults -----------------------------------------------------------


def test_known_values_come_back_with_labels(tmp_path):
    store = load_assumptions(write(tmp_path, GOOD))
    assert get_assumption("units.kg_per_quintal", store=store).value == 100
    stale = get_assumption("costs.stale_thing", store=store)
    assert stale.value == 2 and "stale" in stale.label
    assert get_assumption("costs.design_thing", store=store).label == "design choice"
    assert get_assumption("costs.range_thing", store=store).value == {"low": 0.5, "high": 1.5}


def test_null_assumption_raises(tmp_path):
    store = load_assumptions(write(tmp_path, GOOD))
    with pytest.raises(AssumptionMissing, match="Refusing to guess"):
        get_assumption("costs.pending_thing", store=store)


def test_null_assumption_with_explicit_sensitivity_is_labelled(tmp_path):
    store = load_assumptions(write(tmp_path, GOOD))
    r = get_assumption("costs.pending_thing", sensitivity=5, store=store)
    assert r.value == 5 and "sensitivity" in r.label and "not observed" in r.label


def test_treatment_only_when_caller_allows_it(tmp_path):
    store = load_assumptions(write(tmp_path, GOOD))
    with pytest.raises(AssumptionMissing):
        get_assumption("costs.treated_thing", store=store)
    r = get_assumption("costs.treated_thing", allow_treatment=True, store=store)
    assert r.value is None and r.label == "excluded_cancels_in_comparison"


def test_treatment_flag_does_not_unlock_entries_without_a_treatment(tmp_path):
    store = load_assumptions(write(tmp_path, GOOD))
    with pytest.raises(AssumptionMissing):
        get_assumption("costs.pending_thing", allow_treatment=True, store=store)


def test_cannot_override_a_known_value_with_sensitivity(tmp_path):
    store = load_assumptions(write(tmp_path, GOOD))
    with pytest.raises(ValueError):
        get_assumption("units.kg_per_quintal", sensitivity=1, store=store)


def test_unknown_path_raises(tmp_path):
    store = load_assumptions(write(tmp_path, GOOD))
    with pytest.raises(KeyError):
        get_assumption("costs.nope", store=store)


# -- settings ---------------------------------------------------------------------------------


def test_settings_hide_secrets(tmp_path, monkeypatch):
    for var in ("DATA_GOV_IN_API_KEY", "HTTP_USER_AGENT"):
        monkeypatch.delenv(var, raising=False)
    env = tmp_path / ".env"
    env.write_text("DATA_GOV_IN_API_KEY=abc123testfixture\nHTTP_USER_AGENT=test-agent/0.1\nGEMINI_API_KEY=\n")
    s = load_settings(env)
    assert "abc123testfixture" not in repr(s)
    assert s.secret_presence() == {
        "data_gov_in_api_key": True,
        "gemini_api_key": False,
        "sarvam_api_key": False,
        "google_maps_api_key": False,
        "ceda_api_key": False,
    }
    assert s.http_user_agent == "test-agent/0.1"
