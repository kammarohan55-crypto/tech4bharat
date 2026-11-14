"""Verify the prebuilt vision model (F16) before trusting it: no training, only measurement.

1. Tomato ripeness vs hand labels: a stratified sample of Laboro Tomato TEST tomatoes (same crops as F15),
   Gemini's ripeness mapped to the Laboro bands; the F15 MobileNetV2 path scored on the same crops.
2. Spot check on public Wikimedia Commons photos of potato, onion, beans, brinjal and non-produce images,
   with expected produce/advice labelled by a person from looking at each photo (labels in the run folder).
Every Gemini answer is saved, so the numbers can be audited.
"""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime
from pathlib import Path

import cv2
import numpy as np

from maaru.config import REPO_ROOT
from maaru.quality import ripeness, vision

LABORO = REPO_ROOT / "data" / "raw" / "laboro" / "laboro_tomato"
BAND = {
    "unripe": "green",
    "partly_ripe": "half_ripened",
    "ripe": "fully_ripened",
    "overripe": "fully_ripened",
}

# Human labels for the Commons spot-check photos, set by looking at each image (sources: commons_meta.json)
EXPECTED = {
    "potato_sprouting_0.jpg": ("potato", {"sell_soon_do_not_store"}),
    "potato_sprouting_1.jpg": (
        "other",
        {"good", "sell_soon_do_not_store", "sort_and_sell_soon"},
    ),  # sweet potato
    "potato_green_0.jpg": ("potato", {"sell_soon_do_not_store"}),
    "potato_green_1.jpg": ("potato", {"sell_soon_do_not_store"}),
    "potato_good_0.jpg": (None, {"retake"}),  # Van Gogh painting
    "potato_good_1.jpg": (None, {"retake"}),  # Van Gogh painting
    "onion_rot_0.jpg": ("onion", {"sort_and_sell_now"}),
    "onion_rot_1.jpg": (None, {"retake"}),  # microscope slide
    "onion_good_0.jpg": ("onion", {"good_can_store"}),
    "onion_good_1.jpg": ("onion", {"good_can_store"}),
    "beans_good_0.jpg": ("beans", {"good"}),
    "beans_good_1.jpg": ("beans", {"good", "retake"}),  # plant in a pot
    "tomato_rot_0.jpg": (None, {"retake"}),  # movie logo
    "brinjal_good_0.jpg": (None, {"good", "retake"}),  # street market scene, produce far away
    "brinjal_good_1.jpg": ("brinjal", {"good"}),
}


def _tomato_sample(per_class: int, min_side: int = 120, seed: int = 20261114):
    d = json.loads((LABORO / "annotations" / "test.json").read_text(encoding="utf-8"))
    cats = {c["id"]: c["name"] for c in d["categories"]}
    imgs = {i["id"]: i for i in d["images"]}
    rng = np.random.default_rng(seed)
    out = []
    for cls in ("green", "half_ripened", "fully_ripened"):
        pool = [
            a
            for a in d["annotations"]
            if cats[a["category_id"]] == f"b_{cls}" and min(a["bbox"][2:]) >= min_side
        ]
        for i in rng.choice(len(pool), size=min(per_class, len(pool)), replace=False):
            out.append((cls, pool[int(i)], imgs[pool[int(i)]["image_id"]]["file_name"]))
    return out


def run(commons_dir: Path, per_class: int = 20, pause_s: float = 4.5) -> Path:
    from maaru.backtest.provenance import write_provenance

    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "_vision"
    out = REPO_ROOT / "reports" / "quality" / run_id
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for cls, a, fname in _tomato_sample(per_class):
        im = cv2.imread(str(LABORO / "test" / fname))
        if im is None:
            continue
        x, y, w, h = map(int, a["bbox"])
        crop = im[y : y + h, x : x + w]
        try:
            g = vision.inspect(crop)
            gb = BAND.get(g.ripeness) if g.is_produce and g.photo_ok else None
            gj = g.model_dump()
        except vision.VisionError as exc:
            gb, gj = None, {"error": str(exc)[:120]}
        r = ripeness.assess(crop)
        rows.append(
            {
                "set": "tomato",
                "true": cls,
                "gemini_band": gb,
                "mobilenet_band": r.get("band") if r.get("stage") else None,
                "gemini": gj,
            }
        )
        time.sleep(pause_s)
    spot = []
    for f, (want_produce, want_advice) in EXPECTED.items():
        p = commons_dir / f
        if not p.exists():
            continue
        try:
            g = vision.inspect(cv2.imread(str(p)))
            adv = vision.advice(g)["code"]
            gj = g.model_dump()
        except vision.VisionError as exc:
            adv, gj = "error", {"error": str(exc)[:120]}
        spot.append(
            {
                "file": f,
                "want_produce": want_produce,
                "want_advice": sorted(want_advice),
                "gemini": gj,
                "advice": adv,
                "advice_ok": adv in want_advice,
                "produce_ok": want_produce is None or gj.get("produce") == want_produce,
            }
        )
        time.sleep(pause_s)

    def acc(key):
        ok = [r for r in rows if r[key] is not None]
        return {
            "answered": len(ok),
            "of": len(rows),
            "accuracy_when_answered": round(sum(r[key] == r["true"] for r in ok) / len(ok), 4)
            if ok
            else None,
        }

    m = {
        "run_id": run_id,
        "model": "Gemini (LLM_MODEL in .env), temperature 0, strict JSON schema",
        "tomato_vs_hand_labels": {
            "sample": f"{per_class} per class, big tomatoes >=120 px, Laboro TEST",
            "gemini": acc("gemini_band"),
            "mobilenet_f15": acc("mobilenet_band"),
        },
        "commons_spot_check": {
            "n": len(spot),
            "advice_ok": sum(s["advice_ok"] for s in spot),
            "produce_ok": sum(s["produce_ok"] for s in spot),
        },
    }
    (out / "metrics.json").write_text(json.dumps(m, indent=2), "utf-8")
    (out / "answers.json").write_text(json.dumps({"tomato": rows, "commons": spot}, indent=1), "utf-8")
    meta = commons_dir / "meta.json"
    if meta.exists():
        (out / "commons_meta.json").write_text(meta.read_text(encoding="utf-8"), "utf-8")
    write_provenance(out, {"per_class": per_class, "pause_s": pause_s}, [LABORO.parent / "laboro_tomato.zip"])
    return out
