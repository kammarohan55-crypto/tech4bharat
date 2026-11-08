"""OGD fetcher against a fake API (httpx.MockTransport). All records here are TEST FIXTURES."""

from __future__ import annotations

import json
from datetime import date

import httpx

from maaru.data import ogd
from maaru.data.manifest import Manifest
from maaru.http import PoliteClient

FAKE_KEY = "d" * 56  # test fixture, not a real key


def fake_api(total: int):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        q = request.url.params
        offset, limit = int(q["offset"]), int(q["limit"])
        n = max(0, min(limit, total - offset))
        recs = [
            {"Arrival_Date": "01/01/2024", "Market": f"FixtureMarket{offset + i}", "Modal_Price": "1"}
            for i in range(n)
        ]
        return httpx.Response(200, json={"status": "ok", "total": total, "count": n, "records": recs})

    return handler, calls


def test_fetch_paged_saves_every_page_and_registers_without_key(tmp_path, monkeypatch):
    monkeypatch.setattr(ogd, "_key", lambda: FAKE_KEY)
    monkeypatch.setattr(ogd, "PAGE_SIZE", 2)
    handler, calls = fake_api(total=5)
    root = tmp_path / "repo"
    manifest = Manifest(path=root / "data" / "manifest.json", root=root)
    client = PoliteClient(
        user_agent="t/1", cache_dir=None, transport=httpx.MockTransport(handler), min_interval=0
    )

    rep = ogd.fetch_paged(
        source_id="S3b",
        resource_id="fixture-rid",
        filters={"State": "Karnataka", "Commodity": "Tomato"},
        run_date=date(2026, 11, 7),
        client=client,
        manifest=manifest,
        raw_root=root / "data" / "raw",
        log=lambda m: None,
    )

    assert rep.complete and rep.rows_saved == 5 and len(rep.pages) == 3
    assert [p.name for p in rep.pages][0] == "karnataka_tomato_offset_0000000.json"
    assert calls[0].url.params["filters[Commodity]"] == "Tomato"
    files = manifest.files()
    assert len(files) == 3 and sum(f["rows"] for f in files) == 5
    assert FAKE_KEY not in json.dumps(files)

    # Resume: a second run on the same day re-reads saved pages instead of calling the API.
    rep2 = ogd.fetch_paged(
        source_id="S3b",
        resource_id="fixture-rid",
        filters={"State": "Karnataka", "Commodity": "Tomato"},
        run_date=date(2026, 11, 7),
        client=client,
        manifest=manifest,
        raw_root=root / "data" / "raw",
        log=lambda m: None,
    )
    assert rep2.rows_saved == 5 and len(calls) == 3


def test_fetch_paged_refuses_without_key(monkeypatch):
    monkeypatch.setattr(ogd, "settings", lambda: type("S", (), {"data_gov_in_api_key": None})())
    try:
        ogd._key()
    except ogd.OgdError as exc:
        assert "DATA_GOV_IN_API_KEY" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("expected OgdError")


def test_resume_registers_pages_saved_but_never_registered(tmp_path, monkeypatch):
    monkeypatch.setattr(ogd, "_key", lambda: FAKE_KEY)
    monkeypatch.setattr(ogd, "PAGE_SIZE", 2)
    handler, calls = fake_api(total=3)
    root = tmp_path / "repo"
    out = root / "data" / "raw" / "s3b" / "2026-11-07"
    out.mkdir(parents=True)
    # Simulate a crash after saving page 0 but before registering it.
    orphan = out / "karnataka_tomato_offset_0000000.json"
    orphan.write_text(json.dumps({"status": "ok", "total": 3, "records": [{"Market": "A"}, {"Market": "B"}]}))
    manifest = Manifest(path=root / "data" / "manifest.json", root=root)
    client = PoliteClient(
        user_agent="t/1", cache_dir=None, transport=httpx.MockTransport(handler), min_interval=0
    )
    rep = ogd.fetch_paged(
        source_id="S3b",
        resource_id="fixture-rid",
        filters={"State": "Karnataka", "Commodity": "Tomato"},
        run_date=date(2026, 11, 7),
        client=client,
        manifest=manifest,
        raw_root=root / "data" / "raw",
        log=lambda m: None,
    )
    paths = {f["path"] for f in manifest.files()}
    assert "data/raw/s3b/2026-11-07/karnataka_tomato_offset_0000000.json" in paths
    assert rep.rows_saved == 3 and len(calls) == 1  # only the missing page was fetched
    assert FAKE_KEY not in json.dumps(manifest.files())


def unstable_api(dataset, drop_from_total=0):
    """A fake OGD API whose tie order within a date FLIPS on every call (like replicas that disagree),
    so naive offset paging duplicates some rows and skips others at page boundaries."""
    state = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        state["n"] += 1
        q = request.url.params
        rows_ = [
            r
            for r in dataset
            if "filters[Arrival_Date]" not in q or r["Arrival_Date"] == q["filters[Arrival_Date]"]
        ]
        flip = state["n"] % 2 == 0

        def key(r):
            d, m, y = r["Arrival_Date"].split("/")
            return (y, m, d, r["Market"][::-1] if flip else r["Market"])

        rows_ = sorted(rows_, key=key)
        off, lim = int(q["offset"]), int(q["limit"])
        return httpx.Response(
            200,
            json={"status": "ok", "total": len(rows_) - drop_from_total, "records": rows_[off : off + lim]},
        )

    return handler


def fixture_dataset():
    days = [f"{d:02d}/01/2024" for d in range(1, 8)]
    return [
        {"Arrival_Date": d, "Market": m, "Commodity": "Tomato", "Modal_Price": "1"}
        for d in days
        for m in ("FixtureAa", "FixtureBb", "FixtureCx")
    ]


def run_complete(tmp_path, monkeypatch, handler):
    monkeypatch.setattr(ogd, "_key", lambda: FAKE_KEY)
    monkeypatch.setattr(ogd, "PAGE_SIZE", 4)
    root = tmp_path / "repo"
    return ogd.fetch_history_complete(
        "Tomato",
        run_label="2026-11-07_sorted",
        spot_checks=3,
        client=PoliteClient(
            user_agent="t/1", cache_dir=None, transport=httpx.MockTransport(handler), min_interval=0
        ),
        manifest=Manifest(path=root / "data" / "manifest.json", root=root),
        raw_root=root / "data" / "raw",
        runs_dir=root / "data" / "interim" / "runs",
        resource_id="fixture-rid",
        log=lambda m: None,
    )


def test_verified_history_fetch_survives_unstable_tie_order(tmp_path, monkeypatch):
    data = fixture_dataset()
    run = run_complete(tmp_path, monkeypatch, unstable_api(data))
    s = run.summary
    assert run.complete
    assert s["boundary_dates"], "page size 4 over 3 rows/day must create boundary dates"
    assert s["assembled_rows"] == s["total_reported"] == len(data)
    assert s["assembled_distinct_rows"] == len(data)
    assert all(c["match"] for c in s["spot_checks"])
    assert run.summary_path.exists()


def test_run_is_not_complete_when_totals_disagree(tmp_path, monkeypatch):
    run = run_complete(tmp_path, monkeypatch, unstable_api(fixture_dataset(), drop_from_total=1))
    assert not run.complete


def test_duplicate_plus_skip_with_matching_count_is_not_complete(tmp_path, monkeypatch):
    """The D37 failure: one row served twice and another never served keeps the COUNT right.
    With spot checks off, only the distinct-rows gate can catch it."""
    data = fixture_dataset()

    def handler(request: httpx.Request) -> httpx.Response:
        q = request.url.params
        if "filters[Arrival_Date]" in q:
            rows_ = [r for r in data if r["Arrival_Date"] == q["filters[Arrival_Date]"]]
        else:
            rows_ = sorted(
                data, key=lambda r: (r["Arrival_Date"][6:], r["Arrival_Date"][3:5], r["Arrival_Date"][:2])
            )
            rows_[13] = rows_[12]  # inside page 4 (offsets 12-15): duplicate one row, lose another
        off, lim = int(q["offset"]), int(q["limit"])
        return httpx.Response(
            200, json={"status": "ok", "total": len(rows_), "records": rows_[off : off + lim]}
        )

    monkeypatch.setattr(ogd, "_key", lambda: FAKE_KEY)
    monkeypatch.setattr(ogd, "PAGE_SIZE", 4)
    root = tmp_path / "repo"
    run = ogd.fetch_history_complete(
        "Tomato",
        run_label="2026-11-07_sorted",
        spot_checks=0,
        client=PoliteClient(
            user_agent="t/1", cache_dir=None, transport=httpx.MockTransport(handler), min_interval=0
        ),
        manifest=Manifest(path=root / "data" / "manifest.json", root=root),
        raw_root=root / "data" / "raw",
        runs_dir=root / "data" / "interim" / "runs",
        resource_id="fixture-rid",
        log=lambda m: None,
    )
    assert run.summary["assembled_rows"] == run.summary["total_reported"]  # counts agree...
    assert run.summary["assembled_distinct_rows"] < run.summary["assembled_rows"]  # ...but a row repeats
    assert not run.complete
    assert run.summary["spot_check_count"] == 0 and run.summary["spot_check_seed"] == 20261107
