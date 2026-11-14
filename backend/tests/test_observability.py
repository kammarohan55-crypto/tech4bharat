"""Sentry scrubbing (D66): nothing personal or secret leaves in an error event."""

from maaru import observability


def test_before_send_strips_bodies_queries_users_and_secrets(monkeypatch):
    monkeypatch.setattr(observability, "_secrets", lambda: ["SUPERSECRETKEY123"])
    event = {
        "request": {
            "url": "/api/map/villages",
            "query_string": "q=Kolar",
            "data": "photo-bytes",
            "cookies": {"a": "b"},
            "headers": {"User-Agent": "x", "X-Goog-Api-Key": "k", "Cookie": "c"},
        },
        "user": {"ip_address": "1.2.3.4"},
        "exception": {"values": [{"value": "failed with key SUPERSECRETKEY123"}]},
    }
    out = observability.before_send(event)
    assert (
        "query_string" not in out["request"]
        and "data" not in out["request"]
        and "cookies" not in out["request"]
    )
    assert set(out["request"]["headers"]) == {"User-Agent"}
    assert "user" not in out
    assert "SUPERSECRETKEY123" not in str(out)


def test_disabled_without_dsn():
    assert observability.init_sentry("test") is False  # conftest blanks SENTRY_DSN
