"""Robustness sweep: every API endpoint with odd, empty, huge, wrong-type and hostile inputs. Any HTTP 500 or an
exception is a bug. Paid external services (Gemini, Sarvam) are replaced by functions that fail, so we also see
how each endpoint behaves when its provider is down. No live KMV calls (MAARU_KMV_LIVE=0)."""

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[3]  # repo root (backend/scripts/qa/<file>)

import itertools
import json
import os
import sys

os.environ.update({"SENTRY_DSN": "", "MAARU_AUTO_REFRESH": "0", "MAARU_KMV_LIVE": "0"})
sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient  # noqa: E402

from maaru.api.main import app  # noqa: E402

c = TestClient(app, raise_server_exceptions=False)
bad_strings = [
    "",
    " ",
    "x",
    "'; DROP TABLE cases;--",
    "<script>alert(1)</script>",
    "../../etc/passwd",
    "ಟೊಮೆಟೊ",
    "a" * 5000,
    "\u0000",
    "Tomato\n",
    "null",
    "NaN",
    "1e309",
]
bad_numbers = [0, -1, -0.0, 1e309, 1e12, 0.0001, "10", "ten", None, True, [], {}]
problems = []


def hit(method, path, **kw):
    try:
        r = c.request(method, path, **kw)
    except Exception as exc:  # noqa: BLE001
        problems.append(f"EXC {method} {path} {kw} -> {type(exc).__name__}: {exc}"[:400])
        return None
    if r.status_code >= 500:
        problems.append(
            f"{r.status_code} {method} {path} {json.dumps(kw, default=str)[:200]} -> {r.text[:200]}"
        )
    return r


# GET endpoints with query strings
for path, params in [
    ("/prices/live", ["commodity"]),
    ("/prices/compare", ["commodity", "district"]),
    ("/map/villages", ["q"]),
    ("/map/route", ["village_id", "mandi"]),
    ("/storage/market", ["crop", "market", "variety", "release"]),
    ("/storage/tariffs", ["crop", "bag_kg"]),
    ("/storage/outlook", ["crop"]),
    ("/storage/plain", ["crop", "lang"]),
    ("/costs/known", ["flow", "crop"]),
]:
    hit("GET", path)
    for k in params:
        for v in bad_strings + [str(n) for n in bad_numbers]:
            hit("GET", path, params={k: v})
    for combo in itertools.product(["Tomato", "paddy", "x"], ["Kolar", "", "../x"]):
        hit("GET", path, params=dict(zip(params, combo, strict=False)))
for path in [
    "/health",
    "/crops",
    "/prices/commodities",
    "/schemes",
    "/sell/crops",
    "/map/mandis",
    "/evidence/summary",
    "/storage/crops",
    "/contacts",
    "/storage/contacts",
]:
    hit("GET", path)

# POST JSON endpoints: base valid body, then each field replaced by odd values, then missing, then junk bodies
v = c.get("/map/villages", params={"q": "Kolar"}).json()["villages"][0]["village_id"]
bodies = {
    "/sell/compare": {"crop": "Tomato", "village_id": v, "quantity": 10, "unit": "crates"},
    "/storage/plan": {
        "crop": "paddy",
        "quantity": 10,
        "unit": "quintal",
        "place": "home",
        "money": "own",
        "cash": "six",
    },
    "/storage/advice": {
        "crop": "paddy",
        "quantity": 10,
        "rent": 10,
        "loss_pct": 1,
        "interest_pct": 7,
        "commission_pct": 0,
        "store_place": "home",
    },
    "/cases": {"intent": "sell", "crop": "Tomato", "village_id": v, "crates": 10, "lang": "kn"},
}
for path, base in bodies.items():
    hit("POST", path, json=base)
    for k in base:
        for val in bad_numbers + bad_strings[:8]:
            hit("POST", path, json={**base, k: val})
        hit("POST", path, json={kk: vv for kk, vv in base.items() if kk != k})
    for junk in [None, [], "x", {"a": 1}, {**base, "extra": "field"}]:
        hit("POST", path, json=junk)
    hit("POST", path, content=b"{not json", headers={"Content-Type": "application/json"})
hit("POST", "/cases/not-a-case/resume", json={"answer": {}})
hit("POST", "/cases/../../x/resume", json={"answer": {"approve": True}})

# Providers down: Gemini / Sarvam fail -> endpoints must answer with a clear error, not 500
import maaru.provider_keys as pk  # noqa: E402


def down(*a, **k):
    raise RuntimeError("provider unavailable (test)")


for name in dir(pk):
    if name.startswith(("gemini", "sarvam")) and callable(getattr(pk, name)):
        setattr(pk, name, down)
for text in ["ನನ್ನ ಬಳಿ ಟೊಮೆಟೊ ಇದೆ", "", "a" * 3000, "<script>"]:
    hit("POST", "/intake/text", json={"text": text, "lang": "kn"})
hit("POST", "/intake/audio", files={"file": ("a.webm", b"\x00" * 100, "audio/webm")})
hit("POST", "/intake/audio", files={"file": ("a.webm", b"", "audio/webm")})
hit("POST", "/speech/tts", json={"text": "ನಮಸ್ಕಾರ", "lang": "kn"})
hit("POST", "/speech/tts", json={"text": "", "lang": "kn"})
hit(
    "POST",
    "/quality/check",
    data={"consent": "true"},
    files={"photo": ("x.jpg", b"not an image", "image/jpeg")},
)
hit(
    "POST",
    "/quality/check",
    data={"consent": "false"},
    files={"photo": ("x.jpg", b"\xff\xd8\xff", "image/jpeg")},
)
hit(
    "POST",
    "/quality/check",
    data={"consent": "true"},
    files={"photo": ("x.jpg", b"\xff\xd8\xff" + b"\x00" * 10, "image/jpeg")},
)
hit("POST", "/quality/check", data={"consent": "true"})

print(f"{len(problems)} problems")
for p in problems[:60]:
    print(p)
