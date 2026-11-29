"""Synthetic credentials and provider responses. These tests make no external calls."""

import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from email.utils import format_datetime

import httpx
import pytest
from fastapi.testclient import TestClient

from maaru import observability
from maaru import provider_keys as providers
from maaru.api.prod import app
from maaru.config import Settings, load_settings
from maaru.holdsell import explain_llm
from maaru.llm import slots
from maaru.quality import vision
from maaru.speech import sarvam


@pytest.fixture
def settings(monkeypatch):
    s = Settings(
        gemini_api_key="fixture-ga",
        gemini_extra_keys=("fixture-gb", "fixture-gc"),
        llm_model="fixture",
        sarvam_api_key="fixture-sa",
        sarvam_extra_keys=("fixture-sb", "fixture-sc"),
    )
    providers._pool.cache_clear()
    for module in (slots, vision, explain_llm, sarvam, observability):
        monkeypatch.setattr(module, "settings", lambda: s)
    return s


def test_numbered_settings_override_order_dedup_and_scrubbing(tmp_path, monkeypatch):
    path = tmp_path / ".env"
    path.write_text("GEMINI_API_KEY_10=fixture-ten\nGEMINI_API_KEY_2=old\nGEMINI_API_KEY_5=fixture-two\n")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY_2", "fixture-two")
    s = load_settings(path)
    assert [k.get_secret_value() for k in s.provider_keys("gemini")] == ["fixture-two", "fixture-ten"]
    assert s.secret_presence()["gemini_api_key"]
    monkeypatch.setattr(observability, "settings", lambda: s)
    event = observability.before_send({"extra": {"nested": ["fixture-two", "fixture-ten"]}})
    assert "fixture-" not in json.dumps(event) + repr(s)


def test_all_five_adapters_use_round_robin(settings, monkeypatch):
    calls = []

    def post(url, headers, **kwargs):
        if "x-goog-api-key" in headers:
            calls.append(headers["x-goog-api-key"])
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "OK"}]}}]})
        calls.append(headers["api-subscription-key"])
        if "files" in kwargs:
            return httpx.Response(200, json={"transcript": "fixture"})
        return httpx.Response(200, json={"audios": ["UklGRg=="]})

    monkeypatch.setattr(providers.httpx, "post", post)
    assert slots._call("fixture") == vision._call(b"fixture") == explain_llm._gemini("fixture") == "OK"
    assert slots._call("fixture") == "OK"
    assert sarvam.stt(b"audio")["transcript"] == "fixture"
    assert sarvam.tts("fixture") == b"RIFF"
    sarvam.stt(b"audio")
    sarvam.tts("fixture")
    assert calls == [
        "fixture-ga",
        "fixture-gb",
        "fixture-gc",
        "fixture-ga",
        "fixture-sa",
        "fixture-sb",
        "fixture-sc",
        "fixture-sa",
    ]


def test_concurrent_selection(settings):
    pool = providers._pool("gemini", settings.provider_keys("gemini"))
    with ThreadPoolExecutor(max_workers=12) as workers:
        result = list(workers.map(lambda _: pool.take("model", set()), range(90)))
    assert Counter(result) == {0: 30, 1: 30, 2: 30}


def test_quota_skips_account_and_rejoins_after_retry_after(settings, monkeypatch):
    now = [100.0]
    monkeypatch.setattr(providers.time, "monotonic", lambda: now[0])
    seen = []

    def post(url, headers, **kwargs):
        seen.append(headers["x-goog-api-key"])
        if len(seen) == 1:
            return httpx.Response(429, headers={"Retry-After": "120"})
        return httpx.Response(200)

    monkeypatch.setattr(providers.httpx, "post", post)

    def request():
        return providers.provider_post(settings, "gemini", "model", "https://fixture.invalid", RuntimeError)

    request()
    now[0] += 119
    request()
    request()
    now[0] += 1
    request()
    request()
    assert seen == ["fixture-ga", "fixture-gb", "fixture-gc", "fixture-gb", "fixture-gc", "fixture-ga"]


def test_retry_delays_respect_http_date_and_gemini_retry_info(monkeypatch):
    monkeypatch.setattr(providers.time, "time", lambda: 100)
    date = format_datetime(datetime.fromtimestamp(200, UTC), usegmt=True)
    response = httpx.Response(429, headers={"Retry-After": date})
    assert providers._delay(response, [{"retryDelay": "120.25s"}], 60) == 120.25
    assert providers._delay(response, [], 60) == 100


@pytest.mark.parametrize(
    ("status", "error", "other_scope_works"),
    [
        (403, {"code": "invalid_api_key_error"}, False),
        (402, {"code": "insufficient_quota_error"}, False),
        (503, {"code": "rate_limit_exceeded_error"}, True),
    ],
)
def test_account_vs_endpoint_cooldown(settings, monkeypatch, status, error, other_scope_works):
    calls = []

    def post(url, headers, **kwargs):
        calls.append(headers["api-subscription-key"])
        return httpx.Response(status, json={"error": error}) if len(calls) <= 3 else httpx.Response(200)

    monkeypatch.setattr(providers.httpx, "post", post)

    def request(scope):
        return providers.provider_post(settings, "sarvam", scope, "https://fixture.invalid", RuntimeError)

    with pytest.raises(RuntimeError):
        request("tts")
    with pytest.raises(RuntimeError):
        request("tts")
    if other_scope_works:
        assert request("stt").is_success
    else:
        with pytest.raises(RuntimeError):
            request("stt")
    assert len(calls) == 3 + int(other_scope_works)


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (503, {}),
        (429, {"code": "model_rate_limit_exceeded_error"}),
        (429, {"code": "audio_duration_busy_error"}),
    ],
)
def test_shared_capacity_pauses_without_replay(settings, monkeypatch, status, body):
    calls = []

    def post(*args, **kwargs):
        calls.append(True)
        return httpx.Response(status, json={"error": body})

    monkeypatch.setattr(providers.httpx, "post", post)
    for _ in range(2):
        with pytest.raises(sarvam.SpeechError):
            sarvam.tts("fixture")
    assert len(calls) == 1


def test_invalid_gemini_key_fails_over_but_bad_payload_does_not(settings, monkeypatch):
    responses = iter(
        [
            httpx.Response(400, json={"error": {"details": [{"reason": "API_KEY_INVALID"}]}}),
            httpx.Response(400, text="do not leak fixture-gb"),
        ]
    )
    seen = []

    def post(url, headers, **kwargs):
        seen.append(headers["x-goog-api-key"])
        return next(responses)

    monkeypatch.setattr(providers.httpx, "post", post)
    with pytest.raises(slots.SlotError, match="HTTP 400") as exc:
        slots._call("fixture")
    assert "fixture" not in str(exc.value)
    assert seen == ["fixture-ga", "fixture-gb"]


def test_ambiguous_timeout_does_not_replay_and_site_stays_up(settings, monkeypatch):
    monkeypatch.setattr("maaru.agent.graph.audit", lambda *args: None)
    calls = []

    def post(*args, **kwargs):
        calls.append(True)
        raise httpx.ReadTimeout("fixture-ga")

    monkeypatch.setattr(providers.httpx, "post", post)
    client = TestClient(app)
    for _ in range(2):
        result = client.post("/api/intake/text", json={"text": "fixture", "consent": True})
        assert result.status_code == 503 and "fixture-ga" not in result.text
    assert len(calls) == 1
    assert client.get("/api/health").json()["status"] == "ok"


def test_malformed_provider_success_stays_a_feature_error(settings, monkeypatch):
    monkeypatch.setattr(
        providers.httpx, "post", lambda *a, **k: httpx.Response(200, json={"candidates": None})
    )
    for call, value, error in (
        (slots._call, "fixture", slots.SlotError),
        (vision._call, b"fixture", vision.VisionError),
        (explain_llm._gemini, "fixture", explain_llm.ExplainError),
        (sarvam.stt, b"fixture", sarvam.SpeechError),
        (sarvam.tts, "fixture", sarvam.SpeechError),
    ):
        with pytest.raises(error):
            call(value)


def test_readback_requires_consent_before_calling_sarvam(settings, monkeypatch):
    monkeypatch.setattr(providers.httpx, "post", lambda *a, **k: pytest.fail("unexpected provider call"))
    assert TestClient(app).post("/api/speech/tts", json={"text": "fixture"}).status_code == 403
