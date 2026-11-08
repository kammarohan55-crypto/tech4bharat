"""S3b cleaning rules (DATA_SOURCES §3). Every row below is a TEST FIXTURE, not market data."""

from __future__ import annotations

import pandas as pd

from maaru.data.clean import clean_s3b


def rows(n_days: int, modal=1000, market="FixtureMandi", start="2024-01-01"):
    out = []
    for i, d in enumerate(pd.date_range(start, periods=n_days, freq="D")):
        m = modal(i) if callable(modal) else modal
        out.append(
            {
                "date": d.strftime("%d/%m/%Y"),
                "state": "Karnataka",
                "district": "FixtureDistrict",
                "market": market,
                "commodity": "Tomato",
                "commodity_code": "78",
                "variety": "Local",
                "grade": "FAQ",
                "min_price": str(m - 100),
                "max_price": str(m + 100),
                "modal_price": str(m),
                "source_file_sha256": "fixture",
            }
        )
    return out


def test_bad_rows_are_counted_and_moved_to_issues_not_fixed():
    data = rows(3)
    data[0]["date"] = "31/02/2024"  # impossible date
    data[1]["modal_price"] = "abc"  # unparseable
    data.append({**rows(1, start="2024-02-01")[0], "min_price": "1500", "modal_price": "1000"})  # min > modal
    clean, issues, rep = clean_s3b(pd.DataFrame(data))
    assert rep.counts["unparseable_date"] == 1
    assert rep.counts["unparseable_price"] == 1
    assert rep.counts["min_modal_max_order"] == 1
    assert len(clean) == 1 and len(issues) == 3
    assert set(issues["issue"]) == {"unparseable_date", "unparseable_price", "min_modal_max_order"}


def test_exact_duplicates_dropped_and_disagreeing_duplicates_logged():
    base = rows(2)
    exact = dict(base[0])
    disagree = {**base[1], "modal_price": "1050"}
    clean, issues, rep = clean_s3b(pd.DataFrame([*base, exact, disagree]))
    assert rep.counts["exact_duplicate"] == 1
    assert rep.counts["disagreeing_duplicate_groups"] == 1
    assert len(clean) == 2  # one row per key
    assert (issues["issue"] == "disagreeing_duplicate_kept_first").sum() == 2
    kept = clean[clean["date"] == pd.Timestamp("2024-01-02")]["modal_price"].item()
    assert kept == 1000  # first row in API order


def test_outlier_is_flagged_but_kept():
    series = rows(40, modal=lambda i: 3000 if i == 35 else 1000 + (i % 3) * 10)
    clean, _, rep = clean_s3b(pd.DataFrame(series))
    assert rep.counts["outlier_flagged_kept"] >= 1
    spike = clean[clean["date"] == pd.Timestamp("2024-02-05")]
    assert spike["outlier_flag"].item() and spike["modal_price"].item() == 3000  # flagged, never overwritten


def test_outlier_flags_never_use_future_rows():
    base = rows(30, modal=lambda i: 1000 + (i % 3) * 10)
    with_future = base + rows(10, modal=5000, start="2024-01-31")  # a big jump AFTER day 30
    a, _, _ = clean_s3b(pd.DataFrame(base))
    b, _, _ = clean_s3b(pd.DataFrame(with_future))
    first30 = b[b["date"] <= pd.Timestamp("2024-01-30")].reset_index(drop=True)
    assert a["outlier_flag"].tolist() == first30["outlier_flag"].tolist()


def test_every_clean_row_keeps_provenance():
    clean, _, _ = clean_s3b(pd.DataFrame(rows(5)))
    assert (clean["source"] == "S3b").all()
    assert clean["source_file_sha256"].notna().all()


def test_coverage_reporting_rate_uses_state_trading_days_in_span():
    from maaru.data.pipeline import coverage

    a = rows(10, market="FixtureA")  # reports every day
    b = [r for i, r in enumerate(rows(10, market="FixtureB")) if i % 2 == 0]  # every other day
    clean, _, _ = clean_s3b(pd.DataFrame(a + b))
    cov = coverage(clean).set_index("market")
    assert cov.loc["FixtureA", "reporting_rate"] == 1.0
    # B spans day 1..day 9 (9 state trading days) and reported on 5 of them.
    assert cov.loc["FixtureB", "trading_days"] == 5
    assert cov.loc["FixtureB", "state_trading_days_in_span"] == 9
    assert abs(cov.loc["FixtureB", "reporting_rate"] - 5 / 9) < 1e-3


def test_eligibility_uses_only_pre_test_dates():
    """D32: adding or removing TEST-period rows must not change which mandis are eligible."""
    from maaru.data.pipeline import eligibility

    test_start = pd.Timestamp("2024-01-21")
    a = rows(30, market="FixtureA")  # reports every day, before and after test_start
    b_pre = [r for i, r in enumerate(rows(20, market="FixtureB")) if i % 3 == 0]  # sparse before
    b_post = rows(10, market="FixtureB", start="2024-01-21")  # dense after test_start
    c_post_only = rows(10, market="FixtureC", start="2024-01-21")  # only in the test period
    clean_all, _, _ = clean_s3b(pd.DataFrame(a + b_pre + b_post + c_post_only))
    clean_pre, _, _ = clean_s3b(pd.DataFrame(a + b_pre))
    e_all = eligibility(clean_all, test_start, 0.6).set_index("market")
    e_pre = eligibility(clean_pre, test_start, 0.6).set_index("market")
    assert e_all.loc["FixtureA", "eligible"] and e_pre.loc["FixtureA", "eligible"]
    assert not e_all.loc["FixtureB", "eligible"]  # dense test-period data must not rescue it
    assert (
        e_all.loc["FixtureB", "pre_test_reporting_rate"] == e_pre.loc["FixtureB", "pre_test_reporting_rate"]
    )
    assert not e_all.loc["FixtureC", "eligible"] and e_all.loc["FixtureC", "reason"] == "no pre-test history"


def test_mixed_type_identifiers_are_normalised_to_text(tmp_path):
    data = rows(2)
    data[1]["commodity_code"] = 78  # the real API mixes "78" (text) and 78 (number) across years
    data[1]["modal_price"] = 1000  # numbers may also arrive unquoted
    clean, _, _ = clean_s3b(pd.DataFrame(data))
    assert clean["commodity_code"].tolist() == ["78", "78"]
    clean.to_parquet(tmp_path / "out.parquet")  # must not raise ArrowInvalid


def test_build_only_accepts_verified_complete_runs(tmp_path):
    """Per crop, take the newest verified-complete summary; a partial re-fetch can't drop a crop."""
    import json

    import pytest

    from maaru.data.pipeline import latest_complete_run

    runs = tmp_path / "runs" / "s3b"

    def put(run, crop, complete):
        (runs / run).mkdir(parents=True, exist_ok=True)
        (runs / run / f"run_summary_{crop}.json").write_text(json.dumps({"complete": complete}))

    put("2026-11-07_sorted", "tomato", True)
    put("2026-11-07_sorted", "onion", True)
    put("2026-11-08_sorted", "tomato", True)  # later tomato-only re-fetch
    put("2026-11-09_sorted", "onion", False)  # later onion attempt failed verification
    picked = {p.name: p.parent.name for p in latest_complete_run(tmp_path / "runs", ("Tomato", "Onion"))}
    assert picked == {
        "run_summary_tomato.json": "2026-11-08_sorted",
        "run_summary_onion.json": "2026-11-07_sorted",
    }
    put("2026-11-07_sorted", "onion", False)
    with pytest.raises(FileNotFoundError, match="Onion"):
        latest_complete_run(tmp_path / "runs", ("Tomato", "Onion"))


def test_tiny_pre_test_history_is_not_eligible():
    from maaru.data.pipeline import eligibility

    one_day = rows(1, market="FixtureTiny")  # 1 day before test start -> 100% rate but meaningless
    clean, _, _ = clean_s3b(pd.DataFrame(one_day + rows(30, market="FixtureBig")))
    e = eligibility(clean, pd.Timestamp("2024-03-01"), 0.6, min_days=10).set_index("market")
    assert not e.loc["FixtureTiny", "eligible"] and "pre-test trading days" in e.loc["FixtureTiny", "reason"]
    assert e.loc["FixtureBig", "eligible"]


def test_rename_candidates_are_suggestions_not_merges():
    from maaru.data.pipeline import rename_candidates

    old = rows(5, market="FixtureKolar")
    new = rows(5, market="FixtureKolar APMC", start="2025-11-01")
    clean, _, _ = clean_s3b(pd.DataFrame(old + new))
    cands = rename_candidates(clean)
    assert len(cands) == 1 and cands.iloc[0]["new_market"] == "FixtureKolar APMC"
    assert cands.iloc[0]["human_confirmed"] == ""  # a person must confirm before any merge
    assert clean["market"].nunique() == 2  # the clean table itself is untouched
