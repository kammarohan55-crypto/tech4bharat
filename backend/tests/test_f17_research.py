"""Synthetic boundary fixtures for the separate F17 research archive."""

import numpy as np
import pandas as pd
import pytest

from maaru.holdsell import covariates, market, public_context


def test_calibration_fallback_uses_only_data_available_by_issue():
    from maaru.holdsell import calibrate

    # Deliberately unsorted, with two crops on the first issue.
    issues = pd.to_datetime(["2026-01-12", "2026-01-05", "2026-01-05", "2026-01-19", "2026-01-05"])
    fold = pd.DataFrame({"issue": issues, "vol13": [9, np.nan, 2, 0, np.inf]})
    np.testing.assert_array_equal(calibrate._issue_scales(fold), [9, 2, 2, 5.5, 2])
    fold.loc[0, "vol13"] = 1000
    first = fold.issue == issues.min()
    np.testing.assert_array_equal(calibrate._issue_scales(fold)[first], calibrate._scale(fold[first]))
    fold.loc[first, "vol13"] = np.nan
    assert (calibrate._issue_scales(fold)[first] == 1).all()


def test_market_fit_uses_only_consecutive_weeks_before_issue():
    dates = pd.date_range("2015-01-05", periods=200, freq="W-MON")
    issue = dates[150]
    basis = pd.Series(np.sin(np.arange(200) / 3), index=dates)
    result = market.fitted_basis(basis, issue)
    changed = basis.copy()
    changed.loc[issue:] = 500
    other = market.fitted_basis(changed, issue)
    pd.testing.assert_series_equal(result[0], other[0])
    assert result[1:] == other[1:]
    assert market.fitted_basis(basis.iloc[1::2], issue) is None
    basis.loc[issue - market.WEEK] = np.nan
    assert market.fitted_basis(basis, issue) is None


def test_covariates_are_invariant_to_future_arrivals_prices_and_msp():
    dates = pd.date_range("2018-01-01", periods=210, freq="W-MON")
    issue = dates[154]
    state = pd.Series(np.linspace(7, 8, len(dates)), index=dates)
    arrival = pd.Series(np.arange(len(dates), dtype=float), index=dates)
    msp = pd.DataFrame(
        {"available_at": [dates[0], dates[160]], "msp_inr_per_q": [100, 120], "crop_year": [2018, 2021]}
    )
    target, past, future = covariates.inputs(state, arrival, msp, issue)
    assert future["arrivals"][-1] == pytest.approx(np.log1p(arrival[issue - market.WEEK]))
    state.loc[issue:] = 900
    arrival.loc[issue:] = 1000000
    msp.loc[1, "msp_inr_per_q"] = 5000
    t2, p2, f2 = covariates.inputs(state, arrival, msp, issue)
    np.testing.assert_array_equal(t2, target)
    for key in past:
        np.testing.assert_array_equal(p2[key], past[key])
        np.testing.assert_array_equal(f2[key], future[key])
    arrival.loc[issue - market.WEEK] = np.nan
    assert covariates.inputs(state, arrival, msp, issue) is None


def test_paired_scores_match_release_and_keep_pilot_separate():
    w = {"h": 1, "start": "2027-01-11"}
    for model in ("chronos", "timesfm"):
        w[model + "_plain"] = [80, 90, 100, 110, 120]
        w[model + "_covariates"] = [90, 95, 100, 105, 110]
    run = {
        "week": "2026-12-07",
        "crop": "paddy",
        "release": "a",
        "prospective": True,
        "recorded_at": "2026-12-07T10:00:00+05:30",
        "windows": [w],
    }
    outcome = {"week": run["week"], "crop": "paddy", "release": "a", "h": 1, "actual_log": np.log(100)}
    report = covariates.paired_report([run, {**run, "prospective": False}], [outcome])
    assert (report["pilot_windows"], report["prospective_windows"], report["pending"]) == (1, 1, 0)
    assert len(report["slices"]) == 2
    assert all(s["paired_issues"] == 1 and "pinball_change" not in s for s in report["slices"])
    many_runs, many_outcomes = [], []
    for stamp in pd.date_range(run["week"], periods=52, freq="W-MON"):
        week = stamp.date().isoformat()
        win = {**w, "start": (stamp + pd.Timedelta(weeks=4)).date().isoformat()}
        many_runs.append(
            {**run, "week": week, "release": week, "recorded_at": week + "T10:00:00+05:30", "windows": [win]}
        )
        many_outcomes.append({**outcome, "release": week, "week": week})
    early = covariates.paired_report(many_runs, many_outcomes[:-1])
    assert early["pending"] == 1
    assert all(s["paired_issues"] == 51 and "plain" not in s for s in early["slices"])
    mature = covariates.paired_report(many_runs, many_outcomes)
    assert all(s["paired_issues"] == 52 and s["pinball_change"] < 0 for s in mature["slices"])
    with pytest.raises(ValueError, match="Duplicate prospective"):
        covariates.paired_report([run, {**run, "release": "reissued"}], [outcome])
    assert covariates.paired_report([run], [{**outcome, "release": "b"}])["pending"] == 1
    with pytest.raises(ValueError, match="Duplicate"):
        covariates.paired_report([run], [outcome, outcome])
    with pytest.raises(ValueError, match="cutoff"):
        covariates.paired_report([{**run, "recorded_at": "2027-01-11T01:00:00+05:30"}], [outcome])


def test_policy_guard_uses_announcement_time_and_direct_scope():
    stamp = pd.Timestamp("2023-06-02T21:14:00+05:30")
    assert not public_context.events_for("tur", stamp - pd.Timedelta(seconds=1))
    assert public_context.policy_guards("tur", stamp) == ["policy_notification"]
    assert public_context.policy_guards("black_gram", stamp + pd.Timedelta(days=55))
    assert not public_context.policy_guards("tur", stamp + pd.Timedelta(days=56))
    rice = public_context.events_for("paddy", pd.Timestamp("2023-07-21", tz=public_context.IST))
    assert len(rice) == 1 and not rice[0]["active_guard"] and not rice[0]["direct"]


def test_event_study_excludes_later_years_and_sparse_windows():
    dates = pd.date_range("2018-01-01", "2025-11-30", freq="W-MON")
    df = pd.DataFrame({"week": dates, "crop": "tur", "log_index": np.arange(len(dates)) * 0.01})

    def result(frame):
        return next(r for r in public_context.event_studies(frame) if r["crop"] == "tur")

    original = result(df)
    assert original["prior_years"] == 5
    df.loc[df.week >= "2024-01-01", "log_index"] = 999
    assert result(df) == original
    # tur notification: Fri 2 Jun 2023, 21:14 IST. Its week (Mon 29 May) holds post-news days: never the base.
    df.loc[df.week == "2023-05-29", "log_index"] = 999
    assert result(df) == original
    df.loc[df.week == "2023-06-12", "log_index"] = np.nan
    assert result(df)["actual_log_change"] is None


def test_api_rejects_mixed_release_and_incomplete_market_choice(monkeypatch):
    from fastapi.testclient import TestClient

    from maaru.api.main import app

    monkeypatch.setattr(market, "latest_id", lambda: "current")
    client = TestClient(app)
    assert client.get("/storage/market", params={"crop": "paddy", "release": "old"}).status_code == 409
    assert client.get("/storage/market", params={"crop": "paddy", "market": "SIRSI"}).status_code == 422
    contacts = client.get("/storage/contacts").json()["entries"]
    assert len(contacts) >= 4 and all(c["url"].startswith("https://") and c["kn"] for c in contacts)
    stocks = public_context.central_pool("paddy")
    assert stocks["observed_at"] > stocks["as_of"] and stocks["published_at"] is None
    assert public_context.central_pool("arecanut") is None
