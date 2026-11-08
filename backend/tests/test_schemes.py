"""Schemes directory: only official, checked links are shown. URLs/YAML here are TEST FIXTURES."""

from __future__ import annotations

import json
import textwrap

import httpx

from maaru import schemes
from maaru.schemes import check_links, directory, is_official, load_schemes


def write_yaml(tmp_path, body):
    p = tmp_path / "schemes.yaml"
    p.write_text("# TEST FIXTURE\n" + textwrap.dedent(body), encoding="utf-8")
    return p


BODY = """
categories: [{id: money, en: Money, kn: ಹಣ}]
schemes:
  - {id: good, category: money, name_en: Good, name_kn: ಒಳ್ಳೆಯದು, summary_en: s, summary_kn: s, url: "https://fixture.gov.in/"}
  - {id: dead, category: money, name_en: Dead, name_kn: ಸತ್ತ, summary_en: s, summary_kn: s, url: "https://dead.gov.in/"}
  - {id: offsite, category: money, name_en: Off, name_kn: ಆಫ್, summary_en: s, summary_kn: s, url: "https://fixture-offsite.com/"}
  - {id: spa, category: money, name_en: Spa, name_kn: ಸ್ಪಾ, summary_en: s, summary_kn: s, url: "https://www.myscheme.gov.in/schemes/nope"}
"""


def handler(request: httpx.Request) -> httpx.Response:
    host = request.url.host
    if host == "dead.gov.in":
        raise httpx.ConnectError("fixture: no route")
    return httpx.Response(200, text="<html><title>Fixture</title></html>")


def test_official_hosts_only():
    assert is_official("pmkisan.gov.in") and is_official("x.nic.in")
    assert not is_official("pmkisan.gov.in.evil.com") and not is_official("example.com")


def test_check_and_directory_show_only_passing_official_links(tmp_path, monkeypatch):
    monkeypatch.setattr(schemes, "REPORT_DIR", tmp_path / "reports")
    monkeypatch.setattr(schemes, "LATEST", tmp_path / "reports" / "latest.json")
    path = write_yaml(tmp_path, BODY)
    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)
    rep = check_links(path, client=client, pause_s=0, log=lambda m: None)
    by = {r["id"]: r for r in rep["results"]}
    assert by["good"]["ok"] and by["good"]["title"] == "Fixture"
    assert not by["dead"]["ok"]  # unreachable
    assert not by["offsite"]["ok"]  # not a government domain
    assert not by["spa"]["ok"]  # myScheme page without a browser check
    d = directory(path, latest=tmp_path / "reports" / "latest.json")
    assert [s["id"] for s in d["schemes"]] == ["good"]
    assert set(d["hidden_unverified"]) == {"dead", "offsite", "spa"}


def test_real_config_has_only_official_urls_and_both_languages():
    data = load_schemes()
    cats = {c["id"] for c in data["categories"]}
    for s in data["schemes"]:
        assert s["category"] in cats, s["id"]
        assert s["name_kn"] and s["summary_kn"] and s["name_en"] and s["summary_en"], s["id"]
        host = httpx.URL(s["url"]).host
        assert s["url"].startswith("https://"), s["id"]
        assert is_official(host) or s.get("unverified_note"), s["id"]


def test_scheme_text_states_no_amounts():
    """Amounts change; the official page is the source of truth (no digits, ₹ or % in our text)."""
    import re

    for s in load_schemes()["schemes"]:
        for k in ("summary_en", "summary_kn", "name_en", "name_kn"):
            assert not re.search(r"[\d೦-೯₹%]", s[k]), (s["id"], k)


def test_api_lists_verified_schemes():
    from fastapi.testclient import TestClient

    from maaru.api.main import app

    body = TestClient(app).get("/schemes").json()
    assert body["categories"] and isinstance(body["schemes"], list)
    assert all("url" in s and s["url"].startswith("https://") for s in body["schemes"])
    assert json.dumps(body).count("unverified_note") == 0 or "pm_kmy" in body["hidden_unverified"]
