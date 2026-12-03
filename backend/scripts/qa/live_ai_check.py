"""Live check of the AI paths against the running app (localhost:8080) with real inputs: 4 Commons produce photos
through the photo check and 2 typed requests through intake. Uses the team's Gemini key (6 small calls)."""

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[3]  # repo root (backend/scripts/qa/<file>)

import json

import httpx

BASE = "http://localhost:8080/api"
PHOTOS = ROOT / "data" / "raw" / "commons_spotcheck"
with httpx.Client(timeout=120) as c:
    for name in ["onion_good_0.jpg", "onion_rot_0.jpg", "potato_sprouting_0.jpg", "tomato_rot_0.jpg"]:
        r = c.post(
            f"{BASE}/quality/check",
            data={"consent": "true"},
            files={"file": (name, (PHOTOS / name).read_bytes(), "image/jpeg")},
        )
        d = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        insp = d.get("inspection") or {}
        adv = d.get("advice") or {}
        print(
            name,
            r.status_code,
            "| produce:",
            d.get("produce"),
            "| ai_error:",
            d.get("ai_error"),
            "| advice:",
            (adv.get("en") or adv.get("action") or json.dumps(adv)[:160]) if adv else None,
            "| evidence:",
            (insp.get("evidence_en") or [])[:2],
        )
    for text, lang in [
        ("ನನ್ನ ಬಳಿ ಇಪ್ಪತ್ತು ಕ್ರೇಟ್ ಟೊಮೆಟೊ ಇದೆ, ನಾನು ಕೋಲಾರದವನು", "kn"),
        ("I have 10 bags of onion, 50 kg each, I am in Chintamani", "en"),
    ]:
        r = c.post(f"{BASE}/intake/text", json={"text": text, "lang": lang, "consent": True})
        print("intake", lang, r.status_code, json.dumps(r.json(), ensure_ascii=False)[:400])
