"""Live price board + unit conversions. Every row here is a TEST FIXTURE, not market data."""

from __future__ import annotations

import json
from datetime import date

import httpx
import pandas as pd
import pytest

from maaru.costs.units import inr_per_crate, inr_per_kg
from maaru.data import live, ogd
from maaru.data.manifest import Manifest
from maaru.http import PoliteClient

FAKE_KEY = "c" * 56  # test fixture, not a real key
TODAY = date(2026, 11, 7)


def frame(rows):
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["date"])
    for c in ("district", "market", "commodity", "variety", "grade"):
        df[c] = df[c].astype("string")
    return df


def row(market, d, modal, source="S3b", variety="Local", grade="FAQ"):
    return {
        "date": d,
        "district": "FixtureDistrict",
        "market": market,
        "commodity": "Tomato",
        "variety": variety,
        "grade": grade,
        "min_price": modal - 100.0,
        "max_price": modal + 100.0,
        "modal_price": float(modal),
        "source": source,
    }


# -- units (the one conversion module) ---------------------------------------------------------


def test_inr_per_kg_uses_kg_per_quintal():
    assert inr_per_kg(2500) == 25.0


def test_inr_per_crate_uses_sourced_crate_weight_and_keeps_its_label():
    value, label = inr_per_crate(2000, "Tomato")
    assert value == pytest.approx(20.0 * 15)  # ₹20/kg × tomato_crate_kg from assumptions
    assert label and "stale" in label  # the 2015-16 source label travels with the number


def test_inr_per_crate_is_none_without_a_sourced_crate_weight():
    assert inr_per_crate(2000, "Beans") is None  # never guessed


# -- board ---------------------------------------------------------------------------------------


def test_board_takes_latest_report_per_market_and_prefers_live_on_same_date():
    df = frame(
        [
            row("FixtureA", "2026-11-05", 1000),
            row("FixtureA", "2026-11-06", 1200),  # newer -> shown
            row("FixtureB", "2026-11-07", 900, source="S3b"),
            row("FixtureB", "2026-11-07", 950, source="S3"),  # same date: live wins
        ]
    )
    by = {r["market"]: r for r in live.board(df, "tomato", today=TODAY)["rows"]}
    assert by["FixtureA"]["modal_price"] == 1200 and by["FixtureA"]["days_old"] == 1
    assert by["FixtureB"]["source"] == "S3" and by["FixtureB"]["partial_day"] is True
    assert by["FixtureA"]["modal_per_kg"] == 12.0


def test_summary_compares_same_variety_grade_and_date_only():
    df = frame(
        [
            row("FixtureOld", "2026-11-01", 5000),  # stale: never the "highest"
            row("FixtureA", "2026-11-06", 1200),
            row("FixtureB", "2026-11-06", 800),
            row("FixtureC", "2026-11-06", 3000, variety="Hybrid"),  # other variety: not compared
        ]
    )
    s = live.board(df, "Tomato", today=TODAY)["summary"]
    assert s["compare_date"] == "2026-11-06" and s["variety"] == "Local" and s["grade"] == "FAQ"
    assert s["highest"] == {"modal_price": 1200.0, "markets": ["FixtureA"]}
    assert s["lowest"] == {"modal_price": 800.0, "markets": ["FixtureB"]}
    assert s["spread_modal"] == 400 and s["partial_day"] is False


def test_summary_never_compares_a_mandi_with_itself():
    df = frame([row("FixtureA", "2026-11-06", 1200), row("FixtureA", "2026-11-06", 800, grade="Non-FAQ")])
    assert live.board(df, "Tomato", today=TODAY)["summary"] is None


def test_summary_lists_ties_and_flags_partial_day():
    df = frame(
        [
            row("FixtureA", "2026-11-07", 2000, source="S3"),
            row("FixtureB", "2026-11-07", 1000, source="S3"),
            row("FixtureC", "2026-11-07", 1000, source="S3"),
        ]
    )
    s = live.board(df, "Tomato", today=TODAY)["summary"]
    assert s["lowest"]["markets"] == ["FixtureB", "FixtureC"]
    assert s["partial_day"] is True


def test_unknown_commodity_returns_empty_not_made_up():
    b = live.board(frame([row("FixtureA", "2026-11-06", 1200)]), "Saffron", today=TODAY)
    assert b["rows"] == [] and b["summary"] is None


def test_load_refresh_counts_what_it_drops(tmp_path):
    page = tmp_path / "p.json"
    good = {"Arrival_Date": "06/11/2026", "District": "D", "Market": "FixtureM", "Commodity": "Tomato"}
    good |= {
        "Variety": "Local",
        "Grade": "FAQ",
        "Min_Price": "900",
        "Max_Price": "1100",
        "Modal_Price": "1000",
    }
    recs = [good, {**good}, {**good, "Market": "FixtureBad", "Min_Price": "1500"}]
    recs.append({**good, "Market": "FixtureBadDate", "Arrival_Date": "31/02/2026"})
    page.write_text(json.dumps({"records": recs}))
    df, stats = live.load_refresh(
        live.Refresh("2026-11-07T10:00:00+00:00", [{"path": str(page), "source": "S3b"}])
    )
    assert df["market"].tolist() == ["FixtureM"]
    assert stats["raw_rows"] == 4
    assert stats["dropped"] == {
        "unparseable_date": 1,
        "non_positive_or_missing_price": 0,
        "min_modal_max_order": 1,
        "duplicate_rows": 1,
    }


# -- complete fetching of busy days (D37/D42) ----------------------------------------------------


def busy_day_api(dataset):
    """Fake S3b: one day with more rows than a page; tie order inside a commodity flips each call."""
    state = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        state["n"] += 1
        q = request.url.params
        rows_ = [
            r for r in dataset if "filters[Commodity]" not in q or r["Commodity"] == q["filters[Commodity]"]
        ]
        flip = state["n"] % 2 == 0
        rows_ = sorted(rows_, key=lambda r: (r["Commodity"], r["Market"][::-1] if flip else r["Market"]))
        off, lim = int(q["offset"]), int(q["limit"])
        return httpx.Response(
            200, json={"status": "ok", "total": len(rows_), "records": rows_[off : off + lim]}
        )

    return handler


def test_split_fetch_gets_every_row_of_a_multi_page_day(tmp_path, monkeypatch):
    data = [
        {"Commodity": c, "Market": m, "Arrival_Date": "06/11/2026", "Modal_Price": "1"}
        for c in ("FixtureBeans", "FixtureOkra", "FixtureTomato")
        for m in ("FixtureAa", "FixtureBb", "FixtureCx")
    ]
    monkeypatch.setattr(ogd, "_key", lambda: FAKE_KEY)
    monkeypatch.setattr(ogd, "PAGE_SIZE", 4)
    root = tmp_path / "repo"
    r = ogd.fetch_split_complete(
        source_id="S3b",
        resource_id="fixture-rid",
        filters={"State": "Karnataka", "Arrival_Date": "06/11/2026"},
        sort_key="Commodity",
        filter_key="Commodity",
        record_field="Commodity",
        run_label="fixture_live",
        client=PoliteClient(
            user_agent="t/1",
            cache_dir=None,
            transport=httpx.MockTransport(busy_day_api(data)),
            min_interval=0,
        ),
        manifest=Manifest(path=root / "data" / "manifest.json", root=root),
        raw_root=root / "data" / "raw",
        log=lambda m: None,
    )
    assert r.complete and r.rows == r.total == len(data) and r.distinct == len(data)
    got = sorted((x["Commodity"], x["Market"]) for x in r.records())
    assert got == sorted((x["Commodity"], x["Market"]) for x in data)


def test_refresh_saves_raw_pages_verifies_and_respects_min_gap(tmp_path, monkeypatch):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json={"status": "ok", "total": 0, "records": []})

    monkeypatch.setattr(ogd, "_key", lambda: FAKE_KEY)
    root = tmp_path / "repo"
    kw = dict(
        today=TODAY,
        client=PoliteClient(
            user_agent="t/1", cache_dir=None, transport=httpx.MockTransport(handler), min_interval=0
        ),
        manifest=Manifest(path=root / "data" / "manifest.json", root=root),
        raw_root=root / "data" / "raw",
        index=root / "data" / "interim" / "live" / "latest_refresh.json",
        log=lambda m: None,
    )
    ref = live.refresh(**kw)
    days = int(live.get_assumption("live_prices.lookback_days").value)
    assert len(calls) == 1 + days and len(ref.queries) == 1 + days
    assert ref.complete  # every query: rows == total (0) and distinct
    assert {p["source"] for p in ref.pages} == {"S3", "S3b"}
    with pytest.raises(live.RefreshTooSoon):
        live.refresh(**kw)
    live.refresh(force=True, **kw)
    assert FAKE_KEY not in (root / "data" / "manifest.json").read_text(encoding="utf-8")
