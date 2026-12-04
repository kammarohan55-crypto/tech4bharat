"""Synthetic publisher responses for scheduling and atomic publication tests."""

from datetime import UTC, date, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from maaru import farm_brief
from maaru.api.main import app
from maaru.data import imd_refresh
from maaru.data.imd_bulletin import BulletinFacts, BulletinParseError
from maaru.data.manifest import Manifest
from maaru.http import HttpError, PoliteClient


@pytest.fixture
def publisher(monkeypatch, tmp_path):
    monkeypatch.setattr(imd_refresh, "STATE", tmp_path / "state" / "latest.json")
    monkeypatch.setattr(imd_refresh, "ARCHIVE", tmp_path / "editions")
    manifest = Manifest(tmp_path / "manifest.json", root=tmp_path)
    monkeypatch.setattr(imd_refresh, "Manifest", lambda: manifest)
    requests = []
    mode = {"state": "good"}

    def handler(req):
        requests.append(req.url.path)
        if req.url.path.endswith("agrometk.pdf"):
            if mode["state"] == "network":
                return httpx.Response(503)
            return httpx.Response(200, content=b"Kannada fixture " + mode["state"].encode())
        return httpx.Response(200, content=b"English fixture")

    monkeypatch.setattr(
        imd_refresh,
        "PoliteClient",
        lambda **_: PoliteClient(
            user_agent="maaru-test",
            transport=httpx.MockTransport(handler),
            min_interval=0,
            max_retries=0,
            cache_dir=None,
        ),
    )

    def parse(en, kn):
        assert en == b"English fixture"
        if kn != b"Kannada fixture good":
            raise BulletinParseError("Fixture issue numbers differ")
        return BulletinFacts(
            "1/2026", date(2026, 12, 1), date(2026, 12, 1), date(2026, 12, 7), ("heavy_rainfall",), False
        )

    monkeypatch.setattr(imd_refresh, "parse_bulletin_pair", parse)
    return requests, mode, manifest


def test_daily_check_uses_india_cutoff_without_duplicate_archives(publisher):
    requests, _, manifest = publisher
    morning = datetime(2026, 12, 4, 3, tzinfo=UTC)
    first = imd_refresh.refresh(now=morning)
    assert first.bulletin is not None and len(requests) == 2
    assert imd_refresh.refresh(now=morning + timedelta(hours=2)) == first
    at_cutoff = datetime(2026, 12, 4, 12, 30, tzinfo=UTC)
    second = imd_refresh.refresh(now=at_cutoff)
    assert second.last_checked_at == at_cutoff and len(requests) == 4
    assert imd_refresh.refresh(now=at_cutoff + timedelta(hours=4)) == second
    assert len(manifest.files()) == 2 and all(entry["source_id"] == "S28" for entry in manifest.files())


@pytest.mark.parametrize("failure", ["network", "mismatch"])
def test_failed_check_preserves_last_pair_and_retries_after_pause(publisher, failure):
    requests, mode, manifest = publisher
    initial = datetime(2026, 12, 4, 13, tzinfo=UTC)
    good = imd_refresh.refresh(now=initial)
    mode["state"] = failure
    next_day = initial + timedelta(days=1)
    failed = imd_refresh.refresh(now=next_day)
    assert failed.check_failed and failed.bulletin == good.bulletin == imd_refresh.read_state().bulletin
    assert imd_refresh.refresh(now=next_day + timedelta(minutes=15)) == failed
    assert len(requests) == 4 and len(manifest.files()) == 2
    mode["state"] = "good"
    assert not imd_refresh.refresh(now=next_day + timedelta(hours=1)).check_failed
    assert len(requests) == 6


def test_archive_urls_deliver_each_original_and_expiry_removes_warning_copy(publisher):
    imd_refresh.refresh(now=datetime(2026, 12, 4, 13, tzinfo=UTC))
    item = farm_brief.build_brief(None, today=date(2026, 12, 4))["items"][-1]
    assert item["status"] == "current" and item["checked_on"] == "2026-12-04"
    assert "heavy rain" in item["summary"]["en"]
    assert "ಭಾರಿ ಮಳೆ" in item["summary"]["kn"]
    with TestClient(app) as client:
        for document in item["documents"]:
            lang = document["lang"]
            response = client.get(document["url"].removeprefix("/api"))
            assert response.status_code == 200 and response.headers["content-type"] == "application/pdf"
            assert response.content == (b"English fixture" if lang == "en" else b"Kannada fixture good")
        missing = client.get("/farm-brief/imd/en/" + "0" * 64)
        assert missing.status_code == 404
    expired = farm_brief.build_brief(None, today=date(2026, 12, 8))["items"][-1]
    assert expired["status"] == "stale" and expired["documents"] == item["documents"]
    assert "heavy rain" not in expired["summary"]["en"]
    as_of_yesterday = farm_brief.build_brief(None, today=date(2026, 12, 3))["items"][-1]
    assert "documents" not in as_of_yesterday


def test_bounded_request_stops_an_oversized_stream_without_a_length():
    class Oversized(httpx.SyncByteStream):
        def __iter__(self):
            yield b"12345"
            yield b"67890"
            pytest.fail("PoliteClient continued reading beyond its limit")

    def serve(req):
        assert req.headers["Accept-Encoding"] == "identity"
        return httpx.Response(200, stream=Oversized())

    with PoliteClient(
        user_agent="maaru-test",
        transport=httpx.MockTransport(serve),
        cache_dir=None,
    ) as client:
        with pytest.raises(HttpError, match="download limit"):
            client.get("https://mausam.imd.gov.in/fixture.pdf", max_bytes=8)
