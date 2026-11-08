"""Government schemes directory (F13, D44): official links only, each checked before it is shown.

`config/schemes.yaml` lists the schemes. `check_links()` visits every URL (polite, generic User-Agent,
follows redirects) and records status, final URL and page title in reports/schemes/. The app shows a
scheme only if its latest check passed: HTTP < 400 and the final host is an official government
domain (*.gov.in, *.nic.in, or a domain listed in `official_domains` after a manual check).
"""

from __future__ import annotations

import json
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import yaml

from maaru.config import REPO_ROOT, settings

SCHEMES_PATH = REPO_ROOT / "config" / "schemes.yaml"
REPORT_DIR = REPO_ROOT / "reports" / "schemes"
LATEST = REPORT_DIR / "link_check_latest.json"
_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)


def load_schemes(path: Path = SCHEMES_PATH) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def is_official(host: str, extra: list[str] | None = None) -> bool:
    host = host.lower().split(":")[0]
    return host.endswith((".gov.in", ".nic.in")) or host in {d.lower() for d in (extra or [])}


def check_links(
    path: Path = SCHEMES_PATH, client: httpx.Client | None = None, pause_s: float = 1.0, log=print
) -> dict:
    data = load_schemes(path)
    extra = data.get("official_domains", [])
    own = client is None
    client = client or httpx.Client(
        headers={"User-Agent": settings().http_user_agent or "maaru-mitra"}, follow_redirects=True, timeout=30
    )
    results = []
    try:
        for s in data["schemes"]:
            rec = {"id": s["id"], "url": s["url"]}
            try:
                r = client.get(s["url"])
                final = str(r.url)
                m = _TITLE.search(r.text[:200_000])
                rec |= {
                    "status": r.status_code,
                    "final_url": final,
                    "title": re.sub(r"\s+", " ", m.group(1)).strip()[:160] if m else None,
                    "official_host": is_official(urlsplit(final).netloc, extra),
                }
            except httpx.HTTPError as exc:
                rec |= {
                    "status": None,
                    "final_url": None,
                    "title": None,
                    "official_host": False,
                    "error": type(exc).__name__,
                }
            rec["ok"] = bool(rec.get("status") and rec["status"] < 400 and rec["official_host"])
            # myScheme is a single-page app: the server answers 200 even for a wrong scheme address (the
            # 404 appears only in the browser). Its scheme pages count only after a browser check.
            parts = urlsplit(s["url"])
            if parts.netloc.endswith("myscheme.gov.in") and parts.path.startswith("/schemes/"):
                rec["ok"] = rec["ok"] and bool(s.get("verified_in_browser"))
            # A manual browser check (recorded in schemes.yaml) can confirm a site that blocks
            # automated requests.
            if not rec["ok"] and s.get("verified_in_browser"):
                rec["ok"] = is_official(urlsplit(s["url"]).netloc, extra)
                rec["verified_in_browser"] = s["verified_in_browser"]
            log(f"  {'ok ' if rec['ok'] else 'BAD'} {s['id']:24s} {rec.get('status')} {rec.get('title')}")
            results.append(rec)
            time.sleep(pause_s)
    finally:
        if own:
            client.close()
    report = {
        "checked_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "passed": sum(r["ok"] for r in results),
        "total": len(results),
        "results": results,
    }
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    (REPORT_DIR / f"link_check_{report['checked_at'][:10]}.json").write_text(
        json.dumps(report, indent=2), "utf-8"
    )
    LATEST.write_text(json.dumps(report, indent=2), "utf-8")
    return report


def directory(path: Path = SCHEMES_PATH, latest: Path = LATEST) -> dict:
    """Categories + only the schemes whose latest link check passed, each with its check date."""
    data = load_schemes(path)
    check = (
        json.loads(latest.read_text(encoding="utf-8"))
        if latest.exists()
        else {"results": [], "checked_at": None}
    )
    ok = {r["id"]: r for r in check["results"] if r["ok"]}
    shown = [{**s, "checked_at": check["checked_at"]} for s in data["schemes"] if s["id"] in ok]
    return {
        "categories": data["categories"],
        "schemes": shown,
        "hidden_unverified": [s["id"] for s in data["schemes"] if s["id"] not in ok],
        "checked_at": check["checked_at"],
    }
