"""HTTP client politeness/caching, CLI help, and the /health endpoint. No real network calls.

All responses, keys and YAML written here are TEST FIXTURES."""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from maaru.api.main import app as api_app
from maaru.cli import app as cli_app
from maaru.http import HttpError, PoliteClient

FAKE_KEY = "e" * 56  # test fixture, not a real key


def test_client_sends_generic_user_agent_and_caches_without_key(tmp_path):
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"records": [1, 2]})

    sleeps = []
    with PoliteClient(
        user_agent="maaru-test/0.1",
        cache_dir=tmp_path,
        transport=httpx.MockTransport(handler),
        min_interval=0,
        sleep=sleeps.append,
    ) as c:
        first = c.get("https://api.example.org/r", {"api-key": FAKE_KEY, "limit": 2})
        second = c.get("https://api.example.org/r", {"api-key": FAKE_KEY, "limit": 2})

    assert len(seen) == 1, "second call must come from the disk cache"
    assert seen[0].headers["User-Agent"] == "maaru-test/0.1"
    assert first.json() == {"records": [1, 2]} and second.from_cache
    assert FAKE_KEY not in first.url
    for f in tmp_path.rglob("*"):
        if f.is_file():
            assert FAKE_KEY not in f.read_text(encoding="utf-8", errors="ignore")


def test_client_retries_then_succeeds(tmp_path):
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(503) if calls["n"] < 3 else httpx.Response(200, json={"ok": True})

    with PoliteClient(
        user_agent="t/1", cache_dir=None, transport=httpx.MockTransport(handler), sleep=lambda s: None
    ) as c:
        assert c.get("https://x.org/a").json() == {"ok": True}
    assert calls["n"] == 3


def test_client_error_message_never_contains_key():
    def handler(request):
        return httpx.Response(403, text=f"bad key {FAKE_KEY}")

    with PoliteClient(
        user_agent="t/1", cache_dir=None, transport=httpx.MockTransport(handler), sleep=lambda s: None
    ) as c:
        with pytest.raises(HttpError) as exc:
            c.get("https://x.org/a", {"api-key": FAKE_KEY})
    assert FAKE_KEY not in str(exc.value)


def test_user_agent_must_not_be_an_email():
    with pytest.raises(HttpError, match="email"):
        PoliteClient(user_agent="someone@example.org", cache_dir=None)


def test_cli_help_lists_command_groups():
    result = CliRunner().invoke(cli_app, ["--help"])
    assert result.exit_code == 0
    for group in ("config", "data", "geo", "backtest", "forecast", "api"):
        assert group in result.output


def test_cli_config_validate_passes_on_real_file():
    result = CliRunner().invoke(cli_app, ["config", "validate"])
    assert result.exit_code == 0, result.output
    assert "PASS" in result.output


def test_cli_config_validate_fails_on_broken_file(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("# TEST FIXTURE\na:\n  x: {value: null, status: design}\n")
    result = CliRunner().invoke(cli_app, ["config", "validate", "--path", str(bad)])
    assert result.exit_code == 1
    assert "FAIL" in result.output


def test_health_reports_status_without_secret_values():
    resp = TestClient(api_app).get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["assumptions"]["valid"] is True
    assert set(body["secrets_present"]) == {
        "data_gov_in_api_key",
        "gemini_api_key",
        "sarvam_api_key",
        "google_maps_api_key",
        "ceda_api_key",
    }
    assert all(isinstance(v, bool) for v in body["secrets_present"].values())
    from maaru.integrations.mocks import MOCKS

    assert body["mock_integrations"] and set(body["mock_integrations"]) <= set(
        MOCKS
    )  # every mock is declared


@pytest.mark.parametrize("value", ["1e309", "-1e309", "NaN", "Infinity"])
@pytest.mark.parametrize(
    "path,body",
    [
        ("/sell/compare", '{"crop":"Tomato","village_id":"x","quantity":%s,"unit":"quintal"}'),
        ("/storage/plan", '{"crop":"paddy","quantity":%s,"unit":"quintal","place":"home","money":"own",'
         '"cash":"six"}'),
        ("/storage/advice", '{"crop":"paddy","quantity":%s,"store_place":"home"}'),
        ("/cases", '{"intent":"sell","crop":"Tomato","village_id":"x","crates":%s,"lang":"kn"}'),
    ],
)
def test_non_finite_numbers_are_refused_with_422_not_500(path, body, value):
    """JSON parsers accept 1e309, NaN and Infinity; they must never reach the money maths or crash the error
    reply
    (found by the robustness sweep, 2 Dec 2026)."""
    from fastapi.testclient import TestClient

    from maaru.api.main import app

    r = TestClient(app, raise_server_exceptions=False).post(
        path, content=(body % value).encode(), headers={"Content-Type": "application/json"}
    )
    assert r.status_code == 422, r.text
