"""F15 photo check: USDA stage thresholds, colour shares, days-to-red from the sourced table, API guards.

Colour patches below are test fixtures for the arithmetic only (never shown to users); accuracy claims
come from the Laboro Tomato validation in reports/quality/
"""

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from maaru.quality import ripeness, shelf


def _patch(hue: int, size: int = 96) -> np.ndarray:
    hsv = np.full((size, size, 3), (hue, 200, 200), np.uint8)
    return cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)


def test_usda_thresholds_follow_7cfr_51_1860():
    assert ripeness.usda_stage(0.95, 1.0, 0.02) == "red"
    assert ripeness.usda_stage(0.75, 0.9, 0.02) == "light_red"
    assert ripeness.usda_stage(0.45, 0.6, 0.02) == "pink"
    assert ripeness.usda_stage(0.10, 0.20, 0.02) == "turning"
    assert ripeness.usda_stage(0.0, 0.05, 0.02) == "breakers"
    assert ripeness.usda_stage(0.0, 0.0, 0.02) == "green"


def test_colour_shares_red_green_and_background():
    p = ripeness.params()
    assert ripeness.colour_shares(_patch(2), p)["red"] == 1.0
    g = ripeness.colour_shares(_patch(60), p)
    assert g["red"] == 0.0 and g["changed"] == 0.0
    assert ripeness.colour_shares(_patch(115), p)["pixels"] == 0  # blue crate is not tomato


def test_days_to_red_matches_table_at_measured_temperature():
    t = shelf.table()
    # at exactly 25 °C, light red -> red per cultivar = days(red) - days(light red), straight from Table 2
    want = sorted(r[25][4] - r[25][3] for r in t["cultivars"].values())
    d = shelf.days_to_red("light_red", 25.0)
    assert (d["low"], d["high"]) == (want[0], want[-1])
    assert shelf.days_to_red("red", 25.0)["high"] == 0.0
    hot = shelf.days_to_red("pink", 35.0)
    assert any("outside the measured" in lbl for lbl in hot["labels"])


def test_photo_endpoint_rejects_non_images_and_oversize():
    from maaru.api.main import MAX_PHOTO_BYTES, app

    c = TestClient(app)
    bad = {"file": ("x.jpg", b"not an image", "image/jpeg")}
    assert c.post("/quality/photo", files=bad).status_code == 400
    big = b"0" * (MAX_PHOTO_BYTES + 1)
    assert c.post("/quality/photo", files={"file": ("x.jpg", big, "image/jpeg")}).status_code == 413


@pytest.mark.skipif(not ripeness.MODEL_PATH.exists(), reason="MobileNetV2 ONNX not downloaded")
def test_assess_keeps_stage_inside_network_band():
    r = ripeness.assess(_patch(2, 300))
    assert r["stage"] in ripeness.BANDS[r["band"]]
    assert r["validated"]["test_accuracy"] > 0.8
