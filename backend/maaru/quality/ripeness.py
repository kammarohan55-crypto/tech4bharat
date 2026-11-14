"""Tomato ripeness from a photo (F15): OpenCV colour stage (USDA) + a pretrained MobileNetV2 cross-check.

USDA colour classification (7 CFR §51.1860) grades tomatoes by the share of the surface that has changed
colour: Green (none), Breakers (≤10% tannish-yellow/pink/red), Turning (>10–30%), Pink (>30–60% pink or red),
Light red (>60% pinkish-red or red, ≤90% red), Red (>90% red). We measure those shares with OpenCV:
tomato pixels = saturated, not-too-dark pixels in the red..green hue range (blue/purple, e.g. a blue crate, is
excluded); "red" and "changed" are hue bands tuned on the Laboro Tomato train split and scored on its test
split (reports/quality/). Nothing is stored: the photo is decoded in memory and discarded (no EXIF is read).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from maaru.config import REPO_ROOT, get_assumption

STAGES = ["green", "breakers", "turning", "pink", "light_red", "red"]
STAGES_KN = {
    "green": "ಹಸಿರು",
    "breakers": "ಬಣ್ಣ ಬದಲಾಗುತ್ತಿದೆ",
    "turning": "ತಿರುಗುತ್ತಿದೆ",
    "pink": "ಗುಲಾಬಿ",
    "light_red": "ತಿಳಿ ಕೆಂಪು",
    "red": "ಕೆಂಪು (ಪೂರ್ಣ ಹಣ್ಣು)",
}


@dataclass(frozen=True)
class ColourParams:
    red_hue_max: int  # OpenCV hue 0..180: red if hue <= this or >= red_hue_wrap
    red_hue_wrap: int
    changed_hue_max: (
        int  # not green any more (tannish-yellow/orange/pink/red) if hue <= this or >= red_hue_wrap
    )
    green_hue_max: int  # tomato hues stop here; above it (blue/purple) is background
    sat_min: int
    val_min: int


QUALITY_REPORTS = REPO_ROOT / "reports" / "quality"


def latest_run() -> Path:
    """The validated run (reports/quality/LATEST): its tuned colour params and trained head are used as-is."""
    return QUALITY_REPORTS / (QUALITY_REPORTS / "LATEST").read_text(encoding="utf-8").strip()


@lru_cache(maxsize=1)
def run_metrics() -> dict:
    return json.loads((latest_run() / "metrics.json").read_text(encoding="utf-8"))


def params() -> ColourParams:
    return ColourParams(**run_metrics()["colour_params_tuned_on_train"])


def decode(image_bytes: bytes, max_side: int = 640) -> np.ndarray:
    img = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("not an image")
    s = max_side / max(img.shape[:2])
    return cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA) if s < 1 else img


def colour_shares(bgr: np.ndarray, p: ColourParams, mask: np.ndarray | None = None) -> dict:
    """Shares of tomato-coloured pixels that are red and that have changed from green."""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[..., 0].astype(int), hsv[..., 1], hsv[..., 2]
    tomato = (s >= p.sat_min) & (v >= p.val_min) & ((h <= p.green_hue_max) | (h >= p.red_hue_wrap))
    if mask is not None:
        tomato &= mask
    n = int(tomato.sum())
    if n == 0:
        return {"pixels": 0, "red": None, "changed": None}
    red = tomato & ((h <= p.red_hue_max) | (h >= p.red_hue_wrap))
    changed = tomato & ((h <= p.changed_hue_max) | (h >= p.red_hue_wrap))
    return {"pixels": n, "red": float(red.sum() / n), "changed": float(changed.sum() / n)}


def usda_stage(red: float, changed: float, breaker_min: float) -> str:
    """USDA §51.1860 thresholds on the measured shares (breaker_min: below it we call it Green, i.e.
    noise)."""
    if red > 0.90:
        return "red"
    if red > 0.60:
        return "light_red"
    if red > 0.30:
        return "pink"
    if changed > 0.10:
        return "turning"
    if changed > breaker_min:
        return "breakers"
    return "green"


def laboro_class(stage: str) -> str:
    """Laboro Tomato classes are red-surface bands: fully ≥90%, half 30–89%, green 0–30%."""
    return {"red": "fully_ripened", "light_red": "half_ripened", "pink": "half_ripened"}.get(stage, "green")


def centre_mask(shape: tuple[int, ...], frac: float = 0.9) -> np.ndarray:
    """Ellipse inscribed in the central `frac` of the frame: a close-up or a bounding box is roughly round."""
    m = np.zeros(shape[:2], np.uint8)
    hh, ww = shape[0], shape[1]
    cv2.ellipse(m, (ww // 2, hh // 2), (int(ww * frac / 2), int(hh * frac / 2)), 0, 0, 360, 1, -1)
    return m.astype(bool)


def stage_from_photo(bgr: np.ndarray) -> dict:
    p = params()
    sh = colour_shares(bgr, p, centre_mask(bgr.shape))
    min_px = int(get_assumption("quality.min_tomato_pixels").value)
    if sh["pixels"] < min_px:
        return {
            "stage": None,
            "reason": "no tomato-coloured area found; take a close photo in daylight",
            **sh,
        }
    stage = usda_stage(sh["red"], sh["changed"], float(get_assumption("quality.breaker_min_share").value))
    return {"stage": stage, "stage_kn": STAGES_KN[stage], **sh}


# ---- pretrained neural network (MobileNetV2, ImageNet; ONNX model zoo) as a feature extractor ----
_MEAN = np.array([0.485, 0.456, 0.406], np.float32)
_STD = np.array([0.229, 0.224, 0.225], np.float32)


import threading  # noqa: E402


class MobileNet:
    """MobileNetV2 (ImageNet, ONNX model zoo) run with OpenCV DNN (same outputs as ONNX Runtime within 1e-5,
    checked 14 Nov 2026; avoids a native-DLL clash on Windows)."""

    def __init__(self, onnx_path):
        self.net = cv2.dnn.readNetFromONNX(str(onnx_path))
        self._lock = threading.Lock()  # setInput/forward share state

    def features(self, crops_bgr: list[np.ndarray]) -> np.ndarray:
        x = np.stack(
            [
                (
                    (
                        cv2.cvtColor(
                            cv2.resize(c, (224, 224), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB
                        ).astype(np.float32)
                        / 255
                        - _MEAN
                    )
                    / _STD
                ).transpose(2, 0, 1)
                for c in crops_bgr
            ]
        )
        with self._lock:
            self.net.setInput(x)
            return self.net.forward()


BANDS = {
    "green": ["green", "breakers", "turning"],
    "half_ripened": ["pink", "light_red"],
    "fully_ripened": ["red"],
}
MODEL_PATH = REPO_ROOT / "data" / "raw" / "models" / "mobilenetv2-12.onnx"


@lru_cache(maxsize=1)
def _net() -> tuple[MobileNet, dict]:
    head = np.load(latest_run() / "head.npz")
    return MobileNet(MODEL_PATH), {k: head[k] for k in head.files}


TRAIN_SIDE = (
    96  # the head was trained on whole-box crops resized to 96x96 (evaluate._crops); match it exactly
)


def as_trained(bgr: np.ndarray) -> np.ndarray:
    return cv2.resize(bgr, (TRAIN_SIDE, TRAIN_SIDE), interpolation=cv2.INTER_AREA)


def assess(bgr: np.ndarray) -> dict:
    """Ripeness band from the validated MobileNetV2 head; USDA stage from colour, kept inside that band."""
    bgr = as_trained(bgr)  # same preprocessing as validation for both methods
    col = stage_from_photo(bgr)
    if col["stage"] is None:
        return col
    net, h = _net()
    z = (net.features([bgr]) - h["mean"]) / h["scale"]
    logits = (z @ h["W"] + h["b"])[0]
    prob = np.exp(logits - logits.max())
    prob /= prob.sum()
    band = str(h["classes"][int(prob.argmax())])
    order = ["green", "half_ripened", "fully_ripened"]
    if abs(order.index(band) - order.index(laboro_class(col["stage"]))) == 2:
        # colour says fully red and the network says green (or the reverse): not a tomato photo we can read
        return {
            "stage": None,
            "reason": "colour and network disagree; retake a close photo of one tomato",
            "colour_stage": col["stage"],
            "band": band,
        }
    allowed = BANDS[band]
    stage = col["stage"]
    if stage not in allowed:  # snap to the nearest USDA stage inside the network's band
        i = STAGES.index(stage)
        stage = min(allowed, key=lambda s: abs(STAGES.index(s) - i))
    m = run_metrics()["mobilenet_head_test"]["all"]
    return {
        **col,
        "stage": stage,
        "stage_kn": STAGES_KN[stage],
        "colour_stage": col["stage"],
        "band": band,
        "band_probability": round(float(prob.max()), 3),
        "validated": {
            "run": run_metrics()["run_id"],
            "test_accuracy": m["accuracy"],
            "test_macro_f1": m["macro_f1"],
            "dataset": "Laboro Tomato test split (hand-labelled)",
            "note": "band (green/half/fully ripe) is validated; USDA stage within a band is from colour",
        },
    }
