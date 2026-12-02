"""D89: Krishi Marata Vahini (S21) as the second official price source, side by side with data.gov.in.

All rows below are hand-written test rows (not real reports); the live fetch is replaced so no test touches
the network.
"""

from datetime import date

import pandas as pd
import pytest

from maaru.agent.compare import allowed_crops, rank


def _kmv_frame(rows):
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["date"])
    df["kmv_commodity"] = "TOMATO"
    return df


def _row(market, price, days_old=0, variety="Local", grade="FAQ", source="S3", arrivals=None):
    return {"market": market, "modal_price": price, "days_old": days_old, "variety": variety, "grade": grade,
            "date": f"2026-12-{1 - days_old:02d}" if days_old < 1 else "2026-11-30", "source": source,
            "arrivals_q": arrivals}  # fmt: skip


def test_every_where_to_sell_crop_has_hand_checked_kmv_names():
    from maaru.data.kmv_live import kmv_map

    m = kmv_map()
    assert all(m.get(c) for c in allowed_crops()), sorted(c for c in allowed_crops() if not m.get(c))
    assert m["Tomato"] == ["TOMATO"] and m["Red gram/Arhar/Tur(whole)"] == ["TUR", "REDGRAM"]


def test_rows_keep_only_quintal_prices_in_the_live_window(monkeypatch):
    from maaru.data import kmv_live

    monkeypatch.setenv("MAARU_KMV_LIVE", "1")
    cols = ("market", "date", "arrivals", "unit", "min_price", "max_price", "modal_price")
    frame = _kmv_frame([
        {**dict(zip(cols, v, strict=True)), "district": "Kolar", "variety": "TOMATO", "grade": "AVERAGE"}
        for v in [
            ("KOLAR", "2026-12-01", 900.0, "Quintal", 800.0, 1400.0, 1100.0),
            ("KOLAR", "2026-11-30", 700.0, "Quintal", 800.0, 1300.0, 1060.0),
            ("MALUR", "2026-12-01", 50.0, "Nos", 1.0, 3.0, 2.0),
            ("OLD", "2026-11-01", 5.0, "Quintal", 900.0, 900.0, 900.0),
        ]
    ])  # fmt: skip
    monkeypatch.setattr(kmv_live, "_fetch", lambda names, months, today: ([frame], None))
    out = kmv_live.rows("Tomato", date(2026, 12, 1))
    assert [(r["market"], r["date"], r["modal_price"], r["arrivals_q"]) for r in out["rows"]] == [
        ("KOLAR", "2026-12-01", 1100.0, 900.0)  # newest per market; per-piece and month-old rows left out
    ]
    assert out["rows"][0]["source"] == "S21" and out["error"] is None


def test_a_kmv_failure_leaves_data_gov_in_alone(monkeypatch):
    from maaru.data import kmv_live

    monkeypatch.setenv("MAARU_KMV_LIVE", "1")
    monkeypatch.setattr(kmv_live, "_fetch", lambda names, months, today: ([], "ConnectTimeout: timed out"))
    out = kmv_live.rows("Tomato", date(2026, 12, 1))
    assert out["rows"] == [] and "ConnectTimeout" in out["error"]
    assert kmv_live.rows("Cow", date(2026, 12, 1))["mapped"] is False  # never mapped: no request at all


def test_per_mandi_the_fresher_source_is_used_and_both_are_shown():
    from maaru.agent.options import alias_map

    govt = [_row("Kolar APMC", 1000, days_old=4), _row("Srinivasapur APMC", 1300)]
    k = {"variety": "TOMATO", "grade": "AVERAGE", "source": "S21"}
    kmv = [_row("KOLAR", 1060, arrivals=11250.0, **k), _row("SRINIVASPUR", 1300, arrivals=888.0, **k)]
    dist = {"Kolar": 26.0, "Srinivasapur": 2.0}
    out = rank(govt, dist, None, list(dist), 1.0, None, 80.0, 1, alias_map(), None, kmv)
    by = {o["mandi"]: o for o in out["options"]}
    assert by["Kolar"]["source"] == "S21" and by["Kolar"]["modal_price"] == 1060  # only KMV is fresh
    assert (
        by["Kolar"]["govt"] is None and by["Kolar"]["kmv"]["arrivals_q"] == 11250.0
    )  # 4-day-old govt row is stale
    s = by["Srinivasapur"]
    assert s["source"] == "S21" and s["govt"]["modal_price"] == s["kmv"]["modal_price"] == 1300  # tie -> KMV


def test_side_by_side_matches_only_hand_checked_spellings():
    from maaru.data.markets import side_by_side

    govt = [
        {**_row("Belgaum APMC", 3500), "district": "Belagavi", "min_price": 3000, "max_price": 4000},
        {
            **_row("Channapatna APMC", 1750),
            "district": "Bengaluru South",
            "min_price": 1500,
            "max_price": 2000,
        },
    ]
    rng = {"min_price": 3000, "max_price": 4000}
    kmv = [
        {**_row("BELAGAVI", 3500, source="S21"), "district": "Belagavi", **rng},
        {**_row("C.R.PATNA", 9000, source="S21"), "district": "Hassan", **rng},
    ]
    rows = {r["mandi"]: r for r in side_by_side(govt, kmv)}
    assert rows["Belgaum"]["govt"]["modal_price"] == rows["Belgaum"]["kmv"]["modal_price"] == 3500
    assert rows["Channapatana"]["kmv"] is None  # Channarayapatna (Hassan) is a different town
    assert rows["C.R.Patna"]["govt"] is None
    assert [r["mandi"] for r in side_by_side(govt, kmv, "Hassan")] == ["C.R.Patna"]


@pytest.mark.parametrize(
    "name", ["SRINIVASPUR", "GOWRIBIDNUR", "BINNY MILL (F&V)", "Chikkaballapura", "MULBAGAL"]
)
def test_kmv_spellings_of_pilot_mandis_match(name):
    from maaru.agent.options import alias_map, canonical

    pilots = {canonical(m) for m in alias_map().values()}
    assert canonical(name, alias_map()) in pilots


def test_cached_and_uncached_paths_both_return_rows(monkeypatch):
    """The cached path (no lock, no network) and the fetching path must give the same answer (a variable set
    only on one path crashed 7 of 58 requests in the 2 Dec 2026 load test)."""
    from maaru.data import kmv_live

    monkeypatch.setenv("MAARU_KMV_LIVE", "1")
    frame = _kmv_frame([{"market": "KOLAR", "district": "Kolar", "variety": "TOMATO", "grade": "AVERAGE",
                         "date": "2026-12-01", "arrivals": 9.0, "unit": "Quintal", "min_price": 1.0,
                         "max_price": 3.0, "modal_price": 2.0}])  # fmt: skip
    monkeypatch.setattr(kmv_live, "_fetch", lambda names, months, today: ([frame], None))
    for cached in (True, False):
        monkeypatch.setattr(kmv_live, "_all_cached", lambda *a, c=cached: c)
        out = kmv_live.rows("Tomato", date(2026, 12, 1))
        assert [r["market"] for r in out["rows"]] == ["KOLAR"], cached


def test_a_failed_page_keeps_pages_already_read_and_the_last_read(monkeypatch):
    """Code review, 2 Dec 2026: one failed page must not hide pages read in the same batch, nor the expired
    copy of itself (its rows carry their own dates)."""
    from maaru.data import kmv, kmv_live

    monkeypatch.setattr(kmv_live, "_PAGES", {})
    monkeypatch.setattr(kmv_live, "_FAILED", {})
    old = _kmv_frame([{"market": "KOLAR", "district": "Kolar", "variety": "TOMATO", "grade": "AVERAGE",
                       "date": "2026-12-01", "arrivals": 1.0, "unit": "Quintal", "min_price": 1.0,
                       "max_price": 2.0, "modal_price": 1.5}])  # fmt: skip
    kmv_live._PAGES[("TUR", 2026, 12)] = (-1e9, "2026-12-01T00:00:00+00:00", old)  # expired copy

    class FakeSession:
        url = "https://example.org"

        def __init__(self, timeout):
            pass

        def month(self, n, y, m, waits=()):
            if n == "TUR" and m == 11:
                return b"<table></table>"
            raise RuntimeError("timeout (test)")

        def close(self):
            pass

    monkeypatch.setattr(kmv, "Session", FakeSession)
    monkeypatch.setattr("maaru.data.context.save_raw", lambda *a, **k: None)
    frames, error = kmv_live._fetch(["TUR", "REDGRAM"], [(2026, 11), (2026, 12)], date(2026, 12, 1))
    assert error and ("TUR", 2026, 11) in kmv_live._PAGES  # read before the failure: kept
    assert any(f is old for f in frames)  # the failed page falls back to its last read
    assert ("TUR", 2026, 11) in kmv_live._PAGES and "REDGRAM" in kmv_live._FAILED
