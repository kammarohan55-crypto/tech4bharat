"""F16 any-produce photo check: strict schema, deterministic advice, consent, no EXIF leaves the server.

The vision model is replaced by a fake `call` here (no network); its measured reliability is in
reports/quality/<run>_vision/.
"""

import json

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from maaru.quality import vision


def _form(**kw):
    base = {"photo_ok": True, "is_produce": True, "produce": "onion", "ripeness": "not_applicable",
            "defects": [], "share_affected": "none", "confidence": "high"}  # fmt: skip
    return vision.Inspection.model_validate(base | kw)


@pytest.mark.parametrize(
    ("kw", "code"),
    [
        ({"photo_ok": False}, "retake"),
        ({"is_produce": False, "produce": None}, "retake"),
        ({"defects": ["rot"]}, "sort_and_sell_now"),
        ({"share_affected": "over_20_percent", "defects": ["bruising"]}, "sort_and_sell_soon"),
        (
            {"produce": "potato", "defects": ["greening"], "share_affected": "over_20_percent"},
            "sell_soon_do_not_store",
        ),
        ({"produce": "potato", "defects": ["greening"]}, "sell_soon_do_not_store"),
        ({"produce": "onion", "defects": ["sprouting"]}, "sell_soon_do_not_store"),
        ({"produce": "beans", "defects": ["sprouting"]}, "good"),  # sprouting rule is for stored crops only
        ({"produce": "tomato", "ripeness": "overripe"}, "sort_and_sell_soon"),
        ({"produce": "onion"}, "good_can_store"),
        ({"produce": "brinjal"}, "good"),
    ],
)
def test_advice_rules(kw, code):
    assert vision.advice(_form(**kw))["code"] == code


def test_invalid_model_output_is_rejected_not_guessed():
    calls = []

    def bad(jpeg):
        calls.append(1)
        return json.dumps({"photo_ok": True, "is_produce": True, "produce": "unicorn"})

    with pytest.raises(vision.VisionError):
        vision.inspect(np.zeros((50, 50, 3), np.uint8), call=bad)
    assert len(calls) == 1  # temperature 0: no pointless retry, refuse


def test_prepare_strips_exif_and_downsizes():
    img = np.full((2000, 1500, 3), 120, np.uint8)
    ok, jpg = cv2.imencode(".jpg", img)
    exif_jpeg = jpg.tobytes()[:2] + b"\xff\xe1\x00\x10Exif\x00\x00GPSDATA" + jpg.tobytes()[2:]
    out = vision.prepare(cv2.imdecode(np.frombuffer(exif_jpeg, np.uint8), cv2.IMREAD_COLOR))
    assert b"GPSDATA" not in out and b"Exif" not in out
    assert max(cv2.imdecode(np.frombuffer(out, np.uint8), cv2.IMREAD_COLOR).shape[:2]) == 768


def _jpg():
    ok, jpg = cv2.imencode(".jpg", np.full((64, 64, 3), 90, np.uint8))
    return {"file": ("x.jpg", jpg.tobytes(), "image/jpeg")}


def test_photo_never_leaves_the_server_without_consent(monkeypatch):
    """D84: no consent -> the vision model is never called; only the on-server tomato check runs."""
    from maaru.api.main import app

    def boom(*a, **k):
        raise AssertionError("photo sent to the vision model without consent")

    monkeypatch.setattr(vision, "_call", boom)
    monkeypatch.setattr(vision, "inspect", boom)
    r = TestClient(app).post("/quality/check", files=_jpg())
    assert r.status_code == 200
    body = r.json()
    assert body["inspection"] is None and body["tomato"] is not None and body["consent"] is False


def test_any_crop_check_names_evidence_and_cites_keeping(monkeypatch):
    """With consent: Gemini's form -> code advice; evidence phrases with digits are dropped; keeping is
    the sourced onion limit, never a model number; reliability says how this crop was measured."""
    from maaru.api.main import app

    form = {"photo_ok": True, "is_produce": True, "produce": "onion", "ripeness": "not_applicable",
            "defects": ["sprouting"], "share_affected": "under_5_percent", "confidence": "medium",
            "evidence_en": ["green shoots at the top of two bulbs", "keeps 3 months"],
            "evidence_kn": ["ಎರಡು ಗಡ್ಡೆಗಳ ಮೇಲೆ ಹಸಿರು ಮೊಳಕೆ"]}  # fmt: skip
    monkeypatch.setattr(vision, "_call", lambda jpeg: json.dumps(form))
    r = TestClient(app).post("/quality/check", files=_jpg(), data={"consent": "true"})
    b = r.json()
    assert r.status_code == 200 and b["advice"]["code"] == "sell_soon_do_not_store"
    assert b["inspection"]["evidence_en"] == ["green shoots at the top of two bulbs"]  # digit phrase dropped
    assert b["keeping"]["crop"] == "onion" and b["keeping"]["max_hold_source"].startswith("https://")
    assert b["tomato"] is None
    if b["reliability"]:
        assert b["reliability"]["level"] == "spot_checked"


def test_vision_outage_is_reported_not_guessed(monkeypatch):
    from maaru.api.main import app

    def down(jpeg):
        raise vision.VisionError("quota")

    monkeypatch.setattr(vision, "_call", down)
    b = TestClient(app).post("/quality/check", files=_jpg(), data={"consent": "true"}).json()
    assert b["ai_error"] == "unavailable" and b["advice"] is None and b["tomato"] is None
