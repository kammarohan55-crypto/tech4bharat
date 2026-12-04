"""Farm Brief tests. Price and weather values here are test fixtures."""

from datetime import date

import httpx
import pandas as pd
import pytest

from maaru import farm_brief
from maaru.data import imd_refresh
from maaru.http import PoliteClient

TODAY = date(2026, 12, 4)


@pytest.fixture(autouse=True)
def no_live_imd_archive(monkeypatch):
    monkeypatch.setattr(imd_refresh, "read_state", imd_refresh.SyncState)


def _row(day, price, **overrides):
    return {
        "commodity": "Tomato",
        "district": "Fixture District",
        "market": "Fixture Mandi",
        "variety": "Local",
        "grade": "FAQ",
        "source": "S3b",
        "unit": farm_brief.PRICE_UNIT,
        "date": pd.Timestamp(day),
        "modal_price": price,
        **overrides,
    }


def test_price_comparison_uses_distinct_completed_days_and_matching_scope():
    frame = pd.DataFrame(
        [
            _row("2026-12-01", 1400),
            _row("2026-12-02", 400, unit="INR/kg"),
            _row("2026-12-02", 500, market="Another Mandi"),
            _row("2026-12-02", 600, district="Another District"),
            _row("2026-12-02", 700, grade="Other"),
            _row("2026-12-02", 800, variety="Hybrid"),
            _row("2026-12-02", 900, commodity="Onion"),
            _row("2026-12-02", 1000, source="S3"),
            _row("2026-12-03", 1500),
            _row("2026-12-03", 1600, source="S3"),
            _row("2026-12-04", 1700, source="S3"),
            _row("2026-12-04", 1750),
            _row("2026-12-05", 1800),
        ]
    )
    result = farm_brief.build_brief(
        frame,
        "tomato",
        "fixture mandi",
        "fixture district",
        today=TODAY,
        fetched_at="2026-12-04T04:00:00+00:00",
        refresh_complete=False,
    )
    price = result["items"][0]
    assert price["latest"] == {"date": "2026-12-03", "modal_price": 1500.0, "source": "S3b"}
    assert price["previous"] == {"date": "2026-12-01", "modal_price": 1400.0, "source": "S3b"}
    assert price["change"] == 100.0
    assert price["status"] == "current" and price["unit"] == "INR/quintal"
    assert price["refresh_complete"] is False and "incomplete" in price["summary"]["en"]
    assert [source["id"] for source in price["sources"]] == ["S3b"]
    assert result["districts"] == ["Another District", "Fixture District"]


def test_ambiguous_prices_are_excluded_and_older_report_stays_dated():
    frame = pd.DataFrame(
        [
            _row("2026-12-03", 1600),
            _row("2026-12-03", 1700),
            _row("2026-12-01", 1100),
            _row("2026-12-02", float("inf")),
        ]
    ).drop(columns="unit")  # The existing live DataFrame has an implicit price unit.
    price = farm_brief.build_brief(frame, "Tomato", today=TODAY)["items"][0]
    assert price["status"] == "stale" and price["date"] == "2026-12-01" and price["days_old"] == 3
    assert price["latest"]["modal_price"] == 1100 and price["previous"] is None and price["change"] is None
    assert "No earlier matching report" in price["summary"]["en"]


def test_missing_price_or_location_never_substitutes_another_selection(monkeypatch):
    def unexpected_weather_client():
        raise AssertionError("weather queried without explicit coordinates")

    monkeypatch.setattr(farm_brief, "_weather_client", unexpected_weather_client)
    frame = pd.DataFrame([_row("2026-12-03", 1500)])
    brief = farm_brief.build_brief(frame, "Tomato", district="Other District", today=TODAY)
    assert [(item["kind"], item["status"]) for item in brief["items"]] == [
        ("price", "missing"),
        ("weather", "missing"),
        ("advisory", "reference"),
    ]
    assert farm_brief.build_brief(None, "Tomato", today=TODAY)["items"][0]["status"] == "unavailable"
    assert len(farm_brief.build_brief(frame, today=TODAY)["items"]) == 2


def test_weather_checks_provider_dates_units_and_outage(monkeypatch):
    def handle(request):
        assert request.url.params["timezone"] == "Asia/Kolkata"
        assert request.url.params["latitude"] == "12.123"
        if request.url.params["longitude"] == "77.123":
            return httpx.Response(503)
        return httpx.Response(
            200,
            json={
                "daily_units": {"precipitation_probability_max": "%", "precipitation_sum": "mm"},
                "daily": {
                    "time": ["2026-12-03", "2026-12-04", "2026-12-05", "2026-12-06"],
                    "precipitation_probability_max": [40, 22, 45, 70],
                    "precipitation_sum": [1.0, 0.2, 1.3, 6.0],
                },
            },
        )

    with PoliteClient(
        user_agent="Maaru Mitra test",
        transport=httpx.MockTransport(handle),
        cache_dir=None,
        max_retries=0,
        min_interval=0,
    ) as client:
        monkeypatch.setattr(farm_brief, "_weather_client", lambda: client)
        village = {"name": "Test Place", "name_kn": "ಪರೀಕ್ಷೆಯ ಊರು", "lat": 12.1234, "lon": 76.1234}
        weather = farm_brief.build_brief(None, village=village, today=TODAY)["items"][0]
        assert weather["status"] == "current" and weather["fetched_at"] and weather["date"]
        assert weather["location"] == {"en": "Test Place", "kn": "ಪರೀಕ್ಷೆಯ ಊರು"}
        assert weather["days"] == [
            {"date": "2026-12-04", "precipitation_probability_max_pct": 22, "precipitation_mm": 0.2},
            {"date": "2026-12-05", "precipitation_probability_max_pct": 45, "precipitation_mm": 1.3},
        ]
        unavailable = farm_brief.build_brief(None, latitude=12.123, longitude=77.123, today=TODAY)["items"][0]
        assert unavailable["status"] == "unavailable" and "days" not in unavailable
    farm_brief._forecast.cache_clear()


def test_notice_requires_exact_crop_district_and_active_date():
    def advisory(commodity, district, day):
        return farm_brief.build_brief(None, commodity, district=district, today=date(2026, 12, day))["items"][
            -1
        ]

    current = advisory("tomato", "mandya", 7)
    assert current["status"] == "current" and current["date"] == "2026-12-01"
    assert current["valid_until"] == "2026-12-07"
    assert current["checked_on"] == "2026-12-04"
    assert advisory("Tomato", "Mandya", 3)["status"] == "reference"
    assert advisory("Onion", "Mandya", 4)["status"] == "reference"
    assert advisory("Tomato", "Kolar", 4)["status"] == "reference"
    assert advisory("Tomato", None, 4)["status"] == "reference"
    expired = advisory("Tomato", "Mandya", 8)
    assert expired["status"] == "reference" and expired["date"] is None
    assert expired["sources"][0]["id"] == "imd"
