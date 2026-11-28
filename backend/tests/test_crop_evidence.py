"""Synthetic fixtures exercise calendar cutoffs, comparable prices and published tariff boundaries."""

from datetime import date

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from maaru.api.main import app
from maaru.backtest.crop_evidence import previous_report_errors, route_thresholds
from maaru.costs import cwc


def price_frame(records):
    frame = pd.DataFrame(records, columns=["date", "market", "variety", "modal_price"])
    frame["date"] = pd.to_datetime(frame.date)
    return frame.assign(district="D", grade="FAQ")


def test_previous_price_uses_exact_series_and_seven_calendar_days():
    frame = price_frame(
        [
            ("2022-12-25", "Home", "A", 100),
            ("2022-12-24", "Home", "B", 400),
            ("2023-01-01", "Home", "A", 130),
            ("2023-01-01", "Home", "B", 550),
            ("2023-01-01", "Home", "New", 600),
            ("2023-01-02", "Home", "New", 900),
            ("2023-01-03", "Home", "A", 1000),
        ]
    )
    result = previous_report_errors(frame, pd.Timestamp("2023-01-01"), pd.Timestamp("2023-01-02"), 7)
    assert result == {
        "reported_days_across_series": 2,
        "paired": 1,
        "series_scored": 1,
        "mae_inr_q": 30,
        "median_abs_error_inr_q": 30,
        "wape_pct": 23.08,
    }
    with pytest.raises(ValueError, match="Multiple modal prices"):
        previous_report_errors(pd.concat([frame, frame]), frame.date.min(), frame.date.max(), 7)


def test_switch_uses_yesterdays_board_and_truncates_failed_trip_fallback():
    frame = price_frame(
        [
            ("2022-12-31", "Home", "A", 100),
            ("2022-12-31", "Away", "A", 200),
            ("2023-01-01", "Home", "A", 110),
            ("2023-01-03", "Home", "A", 170),
            ("2023-01-05", "Home", "A", 240),
            ("2023-01-06", "Away", "A", 900),
            ("2023-01-01", "Home", "New", 2),
            ("2023-01-01", "Away", "New", 700),
        ]
    )
    routes = pd.DataFrame(
        [("V1", "Home", 5), ("V1", "Away", 80), ("V2", "Away", 81)],
        columns=["village_id", "mandi", "road_km"],
    )
    start, end = pd.Timestamp("2023-01-01"), pd.Timestamp("2023-01-03")
    result = route_thresholds(frame, routes, start, end, 7, 80, 2)
    assert result["variety"] == "A"
    assert result["villages_by_home_market"] == {"Home": 1}
    assert result["last_decision"] == "2023-01-03"
    assert result["switch_attempts"] == result["failed_trips"] == 2
    assert result["unresolved_at_period_end"] == 1
    assert result["mean_break_even_extra_cost_per_scored_switch_inr_q"] == 60
    assert result["villages_multiple_reachable_markets"] == result["villages_no_reachable_market"] == 1
    assert result["net_gain_inr_q"] is None
    assert route_thresholds(frame, routes, start, end, 7, 4, 2)["villages_no_reachable_market"] == 2


def test_ties_prefer_home_and_same_day_changes_only_affect_realisation():
    frame = price_frame(
        [
            ("2022-12-31", "Home", "A", 100),
            ("2022-12-31", "Away", "A", 100),
            ("2023-01-01", "Home", "A", 100),
            ("2023-01-01", "Away", "A", 400),
            ("2023-01-02", "Home", "A", 200),
            ("2023-01-02", "Away", "A", 120),
        ]
    )
    routes = pd.DataFrame([("V", "Away", 7), ("V", "Home", 3)], columns=["village_id", "mandi", "road_km"])
    result = route_thresholds(frame, routes, pd.Timestamp("2023-01-01"), pd.Timestamp("2023-01-02"), 1, 80, 1)
    assert result["home_decisions"] == result["switch_attempts"] == 1
    assert result["mean_break_even_extra_cost_per_scored_switch_inr_q"] == -80


@pytest.mark.parametrize(
    ("location", "crop", "kg", "rate"),
    [
        ("tumkur", "paddy_non_basmati", 50, 9.59),
        (" Davangere ", "paddy_non_basmati", 35, 7.46),
        ("Hubli", "paddy_non_basmati", 51, 14.78),
        ("Belgaum", "maize", 75, 13.45),
        ("BNG-I/APMC/Yeshwanthpur", "wheat", 100, 17.14),
    ],
)
def test_tariff_warehouse_weight_and_conversion(location, crop, kg, rate):
    for on in (date(2026, 4, 1), date(2027, 3, 31)):
        result = cwc.bag_tariff(location, crop, kg, on)
        assert result["inr_per_bag_month"] == rate
        assert result["inr_per_quintal_month"] == round(rate * 100 / kg, 2)


@pytest.mark.parametrize(
    ("location", "crop", "kg", "on"),
    [
        ("KSWC", "wheat", 25, date(2026, 9, 1)),
        ("Tumkur", "onion", 25, date(2026, 9, 1)),
        ("Tumkur", "paddy_non_basmati", 86, date(2026, 9, 1)),
        ("Tumkur", "maize", 0, date(2026, 9, 1)),
        ("Tumkur", "maize", float("nan"), date(2026, 9, 1)),
        ("Tumkur", "maize", 1e-320, date(2026, 9, 1)),
        ("Tumkur", "maize", 40, date(2026, 3, 31)),
        ("Tumkur", "maize", 40, date(2027, 4, 1)),
    ],
)
def test_tariff_refuses_out_of_scope_inputs(location, crop, kg, on):
    with pytest.raises(ValueError):
        cwc.bag_tariff(location, crop, kg, on)


def test_storage_tariff_api_returns_list_prices_and_rejects_expired_schedule(monkeypatch):
    monkeypatch.setattr(cwc, "market_date", lambda: date(2026, 11, 28))
    client = TestClient(app)
    params = {"crop": "paddy_non_basmati", "bag_kg": 50}
    res = client.get("/storage/tariffs", params=params)
    assert res.status_code == 200
    assert len(res.json()) == 5
    assert next(r for r in res.json() if r["warehouse"] == "Tumkur")["inr_per_quintal_month"] == 19.18
    for invalid in ({"crop": "paddy"}, {"bag_kg": "NaN"}, {"bag_kg": 0}, {"bag_kg": 86}):
        assert client.get("/storage/tariffs", params=params | invalid).status_code == 422
    monkeypatch.setattr(cwc, "market_date", lambda: date(2027, 4, 1))
    assert client.get("/storage/tariffs", params=params).status_code == 422
