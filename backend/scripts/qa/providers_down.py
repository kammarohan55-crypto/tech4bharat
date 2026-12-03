"""Gemini and Sarvam down (network error, HTTP 500/429/503): voice, typing, read-aloud and photo must answer
with a clear error, never a 500. Runs in-process; no real AI calls (the HTTP layer is replaced)."""

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[3]  # repo root (backend/scripts/qa/<file>)
import os
import sys

os.environ.update({"SENTRY_DSN": "", "MAARU_AUTO_REFRESH": "0", "MAARU_KMV_LIVE": "0"})
sys.path.insert(0, str(ROOT / "backend"))
import cv2
import httpx
import numpy as np
from fastapi.testclient import TestClient

import maaru.provider_keys as pk
from maaru.api.main import app

c = TestClient(app, raise_server_exceptions=False)
ok, jpg = cv2.imencode(".jpg", np.full((64, 64, 3), (30, 30, 200), np.uint8))


def run(label):
    out = []
    r = c.post("/intake/text", json={"text": "ನನ್ನ ಬಳಿ ಟೊಮೆಟೊ ಇದೆ", "lang": "kn", "consent": True})
    out.append(("text", r.status_code, r.text[:90]))
    r = c.post(
        "/intake/audio",
        data={"consent": "true"},
        files={"file": ("a.webm", b"\x1a\x45\xdf\xa3" + b"\x00" * 200, "audio/webm")},
    )
    out.append(("audio", r.status_code, r.text[:90]))
    r = c.post("/speech/tts", json={"text": "ನಮಸ್ಕಾರ", "lang": "kn", "consent": True})
    out.append(("tts", r.status_code, r.text[:90]))
    r = c.post(
        "/quality/check", data={"consent": "true"}, files={"file": ("x.jpg", jpg.tobytes(), "image/jpeg")}
    )
    out.append(("photo", r.status_code, r.text[:140]))
    print(label)
    [print("   ", *o) for o in out]


real = httpx.post


def conn(*a, **k):
    raise httpx.ConnectError("no network (test)")


pk.httpx.post = conn
pk._POOLS.clear() if hasattr(pk, "_POOLS") else None
run("NETWORK DOWN")
for code in (500, 429, 503):

    def resp(url, *a, _c=code, **k):
        return httpx.Response(
            _c, json={"error": {"code": _c, "message": "test"}}, request=httpx.Request("POST", url)
        )

    pk.httpx.post = resp
    for n in ("_POOLS", "_pools"):
        if hasattr(pk, n):
            getattr(pk, n).clear()
    pk._OVERLOADED.clear()
    run(f"PROVIDER HTTP {code}")
pk.httpx.post = real
