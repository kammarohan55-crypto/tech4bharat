"""Labelled fixtures exercise the weekly prospective path without borrowing future market outcomes."""

import json
from datetime import date

import numpy as np
import pandas as pd
import pytest

from maaru.holdsell import live
from maaru.holdsell.calibrate import offsets


def window(start="2026-12-28"):
    prices = [90, 95, 100, 105, 110]
    return {
        "h": 1,
        "window_start": start,
        "window_end": (pd.Timestamp(start) + pd.Timedelta(days=27)).date().isoformat(),
        "b1": prices,
        "lightgbm": prices,
        **dict(zip(live.PRICE_KEYS, prices, strict=True)),
    }


def test_scoring_requires_three_complete_weeks_and_actual_publication_in_advance():
    w = window()
    series = pd.Series(
        np.log([96, 98, 100, 102]), index=pd.date_range(w["window_start"], periods=4, freq="W-MON")
    )
    end, next_day, issued = date(2027, 1, 24), date(2027, 1, 25), date(2026, 11, 28)
    assert live.score_window(series, w, end, issued) is None
    assert live.score_window(series, w, next_day, date(2026, 12, 28)) is None
    assert live.score_window(series.iloc[:2], w, next_day, issued) is None
    result = live.score_window(series.iloc[1:], w, next_day, issued)
    assert result["weeks_observed"] == 3
    assert result["actual_log"] == pytest.approx(np.log(100))
    assert result["model"] == result["lightgbm"] == result["b1"]
    assert result["model"]["covered80"] and result["model"]["covered50"]
    assert result["model"]["median_abs_log_error"] == 0


def test_first_observation_wins_and_explicit_pending_count(tmp_path, monkeypatch):
    monkeypatch.setattr(live, "REPORTS", tmp_path)
    marker = tmp_path / "2026-12-07.txt"
    marker.write_text("run")
    (tmp_path / "run").mkdir()
    w = window("2027-01-11")
    rel = {"issued_at": "2026-12-07T02:00:00Z", "crops": {"paddy": {"windows": [w]}}}
    (tmp_path / "run/release.json").write_text(json.dumps(rel))
    data = pd.DataFrame(
        {
            "week": pd.date_range("2027-01-11", periods=4, freq="W-MON"),
            "crop": "paddy",
            "log_index": np.log(99),
        }
    )
    before = live.build_report([marker], [], data, date(2027, 2, 7), "v1")
    assert (before["pending"], before["matured"], before["slices"]) == (1, 0, {})
    after = live.build_report([marker], [], data, date(2027, 2, 8), "v2")
    later = live.build_report(
        [marker], after["new_scores"], data.assign(log_index=np.log(200)), date(2027, 2, 15), "v3"
    )
    assert after["new_scores"][0]["index_sha256"] == "v2"
    assert later["new_scores"] == []
    assert (later["matured"], later["pending"]) == (1, 0)
    assert later["slices"] == after["slices"]
    assert later["v4"] == after["v4"]
    sparse = live.build_report([marker], [], data.iloc[:2], date(2027, 2, 8), "v2")
    assert sparse["mature_insufficient_data"] == 1 and sparse["pending"] == sparse["matured"] == 0


def test_historical_baseline_and_score_lineage_are_pinned(tmp_path, monkeypatch):
    from shutil import copytree

    original = live.REPORTS
    marker = min((original / "live").glob("????-??-??.txt"))
    run = marker.read_text().strip()
    copytree(original / run, tmp_path / run)
    (tmp_path / "live").mkdir()
    from shutil import copy2

    for path in [marker, marker.with_suffix(".scores.json"), original / "live" / f"{run}.b1.json"]:
        copy2(path, tmp_path / "live" / path.name)
    monkeypatch.setattr(live, "REPORTS", tmp_path)
    assert live.score_archives()[1]["matured"] == 0
    sidecar = tmp_path / "live" / f"{run}.b1.json"
    original_bytes = sidecar.read_bytes()
    sidecar.write_bytes(original_bytes + b" ")
    with pytest.raises(ValueError, match="changed"):
        live.score_archives()
    sidecar.write_bytes(original_bytes)
    scored = tmp_path / "live" / marker.with_suffix(".scores.json").name
    doc = live.read(scored)
    live.write(scored, {**doc, "observed_on": "2020-01-01"})
    with pytest.raises(ValueError, match="changed"):
        live.score_archives()


def test_aci_and_disable_persist_only_with_26_distinct_consecutive_issues():
    weeks = pd.date_range("2026-12-07", periods=27, freq="W-MON").strftime("%Y-%m-%d")
    rows = [
        {
            "observed_on": "2027-09-10",
            "crop": "paddy",
            "h": 1,
            "week": week,
            "model": {"pinball": 0.2, "covered80": False, "covered50": True},
            "b1": {"pinball": 0.1},
        }
        for week in weeks
    ]
    assert not live.controls(rows[:25])["paddy/1"]["disabled"]
    assert not live.controls(rows[:24] + rows[25:])["paddy/1"]["disabled"]
    state = live.controls(rows[:26])["paddy/1"]
    assert state["disabled"] and state["n"] == 26
    assert state["alpha80"] < 0.2 and state["alpha50"] > 0.5
    rows[-1]["model"]["pinball"] = 0
    assert live.controls(rows)["paddy/1"]["disabled"]
    fixture = pd.DataFrame({"y": np.arange(100), "q0.1": -1, "q0.9": 1, "q0.25": -0.5, "q0.75": 0.5})
    adjusted = offsets(fixture, (1 - state["alpha80"], 1 - state["alpha50"]))
    assert adjusted["q0.1", "q0.9"] > offsets(fixture)["q0.1", "q0.9"]
    assert adjusted["q0.25", "q0.75"] < offsets(fixture)["q0.25", "q0.75"]
    assert list(live.nested(dict(zip(live.QCOLS, [2, 1, 0, -1, -2], strict=True)))) == [0] * 5


def test_b1_cannot_learn_from_labels_at_or_beyond_issue():
    issue = pd.Timestamp("2026-12-07")
    frame = pd.DataFrame(
        {
            "crop": "paddy",
            "h": 1,
            "issue": pd.to_datetime(["2025-12-08", "2026-12-07"]),
            "target_end": pd.to_datetime(["2026-01-25", "2027-02-07"]),
            "y": [0.01, 3.0],
            "base_log": np.log(100),
        }
    )
    frozen = live.baselines(frame, issue)
    assert frozen == live.baselines(frame.assign(y=[0.01, -3]), issue)
    assert frozen["paddy", 1] == [101] * 5


def test_seasonal_choice_respects_issue_month_horizon_and_lower_quartile():
    weak = {**window(), "b1": [10, 20, 1000, 1200, 2000]}
    strong = {**window(), "b1": [200, 300, 1000, 1200, 2000]}
    assert live.seasonal_choice("onion", date(2027, 1, 4), 100, [strong]) is None
    assert live.seasonal_choice("onion", date(2027, 4, 5), 100, [weak])["h"] is None
    assert live.seasonal_choice("onion", date(2027, 4, 5), 100, [strong])["h"] == 1
    assert live.seasonal_choice("onion", date(2027, 4, 5), 100, [{**strong, "h": 6}])["h"] is None
