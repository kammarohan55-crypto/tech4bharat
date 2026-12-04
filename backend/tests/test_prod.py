"""Production app: API under /api, security headers, rate limit on costly endpoints."""

from fastapi.testclient import TestClient

from maaru.api import prod


def test_api_mounted_with_security_headers():
    r = TestClient(prod.app).get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"
    assert (
        r.headers["X-Frame-Options"] == "DENY"
        and "frame-ancestors 'none'" in r.headers["Content-Security-Policy"]
    )


def test_rate_limit_on_costly_endpoint(monkeypatch):
    monkeypatch.setitem(prod.LIMITS, "/quality/check", 2)
    prod._hits.clear()
    c = TestClient(prod.app)
    bad = {"file": ("x.jpg", b"not an image", "image/jpeg")}
    codes = [c.post("/api/quality/check", files=bad).status_code for _ in range(3)]
    assert codes == [400, 400, 429]


def test_head_on_root_for_uptime_checks():
    assert TestClient(prod.app).head("/").status_code in (200, 503)  # 503 only when the PWA is not built


def test_news_route_and_webp_content_type(monkeypatch, tmp_path):
    (tmp_path / "index.html").write_text("app shell", encoding="utf-8")
    assets = tmp_path / "news"
    assets.mkdir()
    (assets / "price.webp").write_bytes(b"fixture")
    monkeypatch.setattr(prod, "DIST", tmp_path)
    with TestClient(prod.app) as client:
        assert client.get("/news").text == "app shell"
        photo = client.get("/news/price.webp")
        assert photo.status_code == 200
        assert photo.headers["content-type"] == "image/webp"
        assert photo.content == b"fixture"
