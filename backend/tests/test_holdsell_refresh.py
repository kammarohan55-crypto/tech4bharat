"""Small labelled test fixtures for weekly source checks, safe replacements and retry behaviour."""

from datetime import date

import pandas as pd
import pytest

from maaru.holdsell import refresh as weekly


def test_empty_report_must_match_the_requested_partition():
    page = b"Commodity Wise Daily Report For NOVEMBER --2026 Commodity SUNFLOWER SEED</b>"
    period, today = pd.Period("2026-11", "M"), date(2026, 11, 27)
    with pytest.raises(weekly.kmv.KmvError, match="empty"):
        weekly._report(page, "sunflower", "SUNFLOWER SEED", period, today)
    page += b"<td>No Records Found </td>"
    assert weekly._report(page, "sunflower", "SUNFLOWER SEED", period, today).empty
    with pytest.raises(weekly.kmv.KmvError, match="wrong report"):
        weekly._report(page, "sunflower", "SUNFLOWER", period, today)


def test_month_replacement_preserves_history_and_both_aliases_on_failure(tmp_path):
    first, today = pd.Period("2026-11", "M"), date(2026, 11, 27)
    base, dest = tmp_path / "source.parquet", tmp_path / "merged.parquet"
    original = pd.DataFrame(
        {
            "crop": ["tur"] * 4,
            "kmv_commodity": ["TUR", "TUR", "REDGRAM", "REDGRAM"],
            "date": pd.to_datetime(["2002-01-01", "2026-11-20", "2026-11-21", "2026-11-21"]),
            "market": ["A", "A", "A", "B"],
            "variety": "test",
            "grade": "test",
            "unit": "test",
            "price": [1, 2, 3, 7],
        }
    )
    original.to_parquet(base, index=False)
    parts = {("tur", name, first): frame.copy() for name, frame in original.iloc[1:].groupby("kmv_commodity")}
    parts["tur", "TUR", first]["price"] = 4
    weekly.merge_months(base, dest, parts, first, today)
    merged = pd.read_parquet(dest).sort_values("date")
    assert list(merged.price) == [1, 4, 3, 7]
    before = dest.read_bytes()
    parts["tur", "REDGRAM", first] = parts["tur", "REDGRAM", first].iloc[:1]
    with pytest.raises(weekly.kmv.KmvError, match="market rows"):
        weekly.merge_months(base, dest, parts, first, today)
    assert dest.read_bytes() == before
    pd.testing.assert_frame_equal(pd.read_parquet(base), original)


@pytest.mark.parametrize(
    "change",
    ["replacement", "withdrawal", "wrong-price", "duplicate", "lost-neighbor", "unconfirmed", "wrong-parent"],
)
def test_review_only_allows_the_exact_verified_source_transition(tmp_path, change):
    first, today = pd.Period("2026-12", "M"), date(2026, 12, 11)
    base, dest = tmp_path / "source.parquet", tmp_path / "merged.parquet"
    before = {
        "grade": "AVERAGE", "district": "D",
        "arrivals": 4, "min_price": 100, "max_price": 130, "modal_price": 110,
    }
    after = {**before, "grade": "FAQ", "modal_price": 120}
    scope = {"market": "A", "variety": "X", "unit": "Q"}
    row = {"crop": "soyabean", "kmv_commodity": "SOYABEEN", "date": pd.Timestamp("2026-12-04"), **scope}
    neighbor = {**row, **before, "market": "B"}
    review = {
        "crop": row["crop"], "commodity": row["kmv_commodity"], "trade_date": "2026-12-04",
        "confirmed_on": "2026-12-10", **scope, "before": before,
        "after": None if change == "withdrawal" else after,
    }
    prior = {**row, **before}
    if change == "wrong-parent":
        prior["arrivals"] += 1
    pd.DataFrame([prior, neighbor]).to_parquet(base, index=False)
    rows = [] if change == "lost-neighbor" else [neighbor]
    if review["after"]:
        corrected = {**row, **after}
        if change == "wrong-price":
            corrected["modal_price"] += 1
        rows.extend([corrected, corrected] if change == "duplicate" else [corrected])
    if change == "unconfirmed":
        review["confirmed_on"] = "2026-12-12"
    parts = {(row["crop"], row["kmv_commodity"], first): pd.DataFrame(rows)}

    if change in {"replacement", "withdrawal"}:
        assert weekly.merge_months(base, dest, parts, first, today, [review]) == [review]
        assert pd.read_parquet(dest).to_dict("records") == rows
        assert weekly.merge_months(dest, tmp_path / "retry.parquet", parts, first, today, [review]) == []
    else:
        with pytest.raises(weekly.kmv.KmvError, match="would remove recorded market rows"):
            weekly.merge_months(base, dest, parts, first, today, [review])
        assert not dest.exists()


@pytest.mark.parametrize("old_pointer", [True, False])
def test_retry_promotes_completed_archive_or_preserves_newer_manual_release(
    tmp_path, monkeypatch, old_pointer
):
    today, week = date(2026, 11, 27), "2026-11-23"
    monkeypatch.setattr(weekly, "WORK", tmp_path / "work")
    monkeypatch.setattr(weekly, "REPORTS", tmp_path)
    monkeypatch.setattr(
        weekly, "latest_release", lambda: {"issued_at": "2026-11-01" if old_pointer else "2026-11-28"}
    )
    (tmp_path / "live").mkdir()
    (tmp_path / "weekly_run").mkdir()
    (tmp_path / "weekly_run/release.json").write_text('{"issued_at":"2026-11-27"}')
    (tmp_path / "live" / f"{week}.txt").write_text("weekly_run")
    pointer = tmp_path / "LATEST_RELEASE"
    pointer.write_text("manual_run")
    assert weekly.refresh_week(today) == f"Already published for {week}: weekly_run"
    assert pointer.read_text() == ("weekly_run" if old_pointer else "manual_run")
