"""D86: an overloaded Gemini model (HTTP 503) falls back once to the configured model; no retry on timeout."""

import httpx
import pytest

from maaru import provider_keys as pk
from maaru.config import Settings


class Boom(RuntimeError):
    pass


@pytest.fixture
def s(monkeypatch):
    pk._pool.cache_clear()
    return Settings(gemini_api_key="fixture-key-a", llm_model="primary-model")


def test_overloaded_primary_falls_back_once(monkeypatch, s):
    urls = []

    def post(url, **kw):
        urls.append(url)
        if "primary-model" in url:
            return httpx.Response(503, json={"error": {"code": 503, "status": "UNAVAILABLE"}})
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "{}"}]}}]})

    monkeypatch.setattr(pk.httpx, "post", post)
    r = pk.gemini_generate(s, {"contents": []}, Boom)
    assert r.status_code == 200 and len(urls) == 2
    assert "primary-model" in urls[0] and "primary-model" not in urls[1]


def test_timeout_is_never_retried(monkeypatch, s):
    calls = []

    def post(url, **kw):
        calls.append(url)
        raise httpx.ReadTimeout("slow")

    monkeypatch.setattr(pk.httpx, "post", post)
    with pytest.raises(Boom):
        pk.gemini_generate(s, {"contents": []}, Boom)
    assert len(calls) == 1


def test_bad_request_is_not_sent_to_the_fallback(monkeypatch, s):
    calls = []

    def post(url, **kw):
        calls.append(url)
        return httpx.Response(400, json={"error": {"code": 400, "message": "bad schema"}})

    monkeypatch.setattr(pk.httpx, "post", post)
    with pytest.raises(Boom):
        pk.gemini_generate(s, {"contents": []}, Boom)
    assert len(calls) == 1
