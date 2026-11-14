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


def test_inspect_endpoint_requires_consent():
    from maaru.api.main import app

    ok, jpg = cv2.imencode(".jpg", np.full((64, 64, 3), 90, np.uint8))
    r = TestClient(app).post("/quality/inspect", files={"file": ("x.jpg", jpg.tobytes(), "image/jpeg")})
    assert r.status_code == 403
