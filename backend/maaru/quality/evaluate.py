"""Validate the photo ripeness methods on Laboro Tomato (real, hand-labelled; CC BY-NC-SA 4.0).

Each annotated tomato is a sample; its label is the Laboro class (fully ripened ≥90% red, half 30–89%,
green <30%).
Colour method: hue bands tuned on the TRAIN split only (macro-F1), then scored once on the TEST split.
Neural method: pretrained MobileNetV2 (ImageNet, ONNX model zoo) features + logistic regression fitted
on TRAIN,
scored on TEST. "Realistic" crops use the bounding box with a centre ellipse (what a farmer close-up gives);
"ideal" uses the hand-drawn mask (upper bound). Outputs: reports/quality/<run>/ (metrics, summary, head.npz).
"""

from __future__ import annotations

import itertools
import json
from datetime import UTC, datetime
from pathlib import Path

import cv2
import numpy as np

from maaru.config import REPO_ROOT
from maaru.quality.ripeness import (
    ColourParams,
    MobileNet,
    centre_mask,
    colour_shares,
    laboro_class,
    usda_stage,
)

LABORO = REPO_ROOT / "data" / "raw" / "laboro"
MODEL = REPO_ROOT / "data" / "raw" / "models" / "mobilenetv2-12.onnx"
CLASSES = ["green", "half_ripened", "fully_ripened"]
CACHE = REPO_ROOT / "data" / "interim" / "laboro_crops.npz"


def _crops(split: str, side: int = 96):
    d = json.loads((LABORO / "laboro_tomato" / "annotations" / f"{split}.json").read_text(encoding="utf-8"))
    cats = {c["id"]: c["name"] for c in d["categories"]}
    by_img: dict[int, list] = {}
    for a in d["annotations"]:
        by_img.setdefault(a["image_id"], []).append(a)
    X, M, y, big = [], [], [], []
    for im in d["images"]:
        img = cv2.imread(str(LABORO / "laboro_tomato" / split / im["file_name"]), cv2.IMREAD_REDUCED_COLOR_2)
        if img is None:
            continue
        for a in by_img.get(im["id"], []):
            x, yy, w, h = (v / 2 for v in a["bbox"])
            x0, y0, x1, y1 = int(x), int(yy), int(x + w) + 1, int(yy + h) + 1
            if w < 8 or h < 8:
                continue
            crop = img[y0:y1, x0:x1]
            m = np.zeros(img.shape[:2], np.uint8)
            for poly in a["segmentation"]:
                pts = (np.array(poly).reshape(-1, 2) / 2).astype(np.int32)
                cv2.fillPoly(m, [pts], 1)
            X.append(cv2.resize(crop, (side, side), interpolation=cv2.INTER_AREA))
            M.append(cv2.resize(m[y0:y1, x0:x1], (side, side), interpolation=cv2.INTER_NEAREST))
            name = cats[a["category_id"]]
            y.append(CLASSES.index(name[2:] if name[2:] != "green" else "green"))
            big.append(name.startswith("b_"))
    return np.array(X), np.array(M).astype(bool), np.array(y), np.array(big)


def load():
    if CACHE.exists():
        z = np.load(CACHE)
        return {k: z[k] for k in z.files}
    out = {}
    for s in ("train", "test"):
        X, M, y, b = _crops(s)
        out |= {f"{s}_X": X, f"{s}_M": M, f"{s}_y": y, f"{s}_big": b}
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(CACHE, **out)
    return out


def _confusion(y, p, k=3):
    return np.bincount(y * k + p, minlength=k * k).reshape(k, k)


def _f1(y, p):
    c = _confusion(np.asarray(y), np.asarray(p))
    tp, fp, fn = np.diag(c), c.sum(0) - np.diag(c), c.sum(1) - np.diag(c)
    with np.errstate(invalid="ignore", divide="ignore"):
        f = np.where(tp > 0, 2 * tp / (2 * tp + fp + fn), 0.0)
    return float(f.mean())


def fit_softmax(X, y, l2: float, k: int = 3, iters: int = 400, lr: float = 0.5):
    """Class-balanced multinomial logistic regression (plain NumPy, full-batch gradient descent)."""
    n, d = X.shape
    w_cls = n / (k * np.bincount(y, minlength=k))
    sw = w_cls[y] / w_cls[y].mean()
    Y = np.eye(k)[y]
    W, b = np.zeros((d, k)), np.zeros(k)
    for _ in range(iters):
        z = X @ W + b
        z -= z.max(1, keepdims=True)
        P = np.exp(z)
        P /= P.sum(1, keepdims=True)
        G = (P - Y) * sw[:, None] / n
        W -= lr * (X.T @ G + l2 * W)
        b -= lr * G.sum(0)
    return W, b


def predict_softmax(X, W, b):
    return (X @ W + b).argmax(1)


def colour_predict(X, M, prm: ColourParams, breaker_min: float, ideal: bool):
    cm = centre_mask(X.shape[1:])
    out = []
    for i in range(len(X)):
        sh = colour_shares(X[i], prm, M[i] if ideal else cm)
        st = "green" if sh["red"] is None else usda_stage(sh["red"], sh["changed"], breaker_min)
        out.append(CLASSES.index(laboro_class(st)))
    return np.array(out)


def tune_colour(X, M, y):
    best = None
    for rh, wrap, ch, sat in itertools.product((6, 10, 14, 18, 22), (160, 170), (22, 28, 34), (50, 80, 110)):
        prm = ColourParams(
            red_hue_max=rh, red_hue_wrap=wrap, changed_hue_max=ch, green_hue_max=90, sat_min=sat, val_min=50
        )
        f = _f1(y, colour_predict(X, M, prm, 0.02, ideal=False))
        if best is None or f > best[0]:
            best = (f, prm)
    return best


def report(y, p, big):
    def one(mask):
        return {
            "n": int(mask.sum()),
            "accuracy": round(float((y[mask] == p[mask]).mean()), 4),
            "macro_f1": round(_f1(y[mask], p[mask]), 4),
            "confusion_rows_true_cols_pred": _confusion(y[mask], p[mask]).tolist(),
        }

    return {"all": one(np.ones(len(y), bool)), "big_tomatoes": one(big), "cherry": one(~big)}


def run() -> Path:
    from maaru.backtest.provenance import write_provenance

    d = load()
    best = tune_colour(d["train_X"], d["train_M"], d["train_y"])
    assert best is not None
    f1_train, prm = best
    col_test = colour_predict(d["test_X"], d["test_M"], prm, 0.02, ideal=False)
    col_ideal = colour_predict(d["test_X"], d["test_M"], prm, 0.02, ideal=True)

    net = MobileNet(MODEL)
    feats = {
        s: np.concatenate(
            [net.features(list(d[f"{s}_X"][i : i + 64])) for i in range(0, len(d[f"{s}_X"]), 64)]
        )
        for s in ("train", "test")
    }
    mean, scale = feats["train"].mean(0), feats["train"].std(0) + 1e-6
    Xtr, Xte, ytr = (feats["train"] - mean) / scale, (feats["test"] - mean) / scale, d["train_y"]
    rng = np.random.default_rng(20261114)  # L2 chosen on a held-out 20% of TRAIN; TEST is scored once
    hold = rng.random(len(ytr)) < 0.2
    l2 = max(
        (1e-4, 1e-3, 1e-2, 1e-1),
        key=lambda a: _f1(ytr[hold], predict_softmax(Xtr[hold], *fit_softmax(Xtr[~hold], ytr[~hold], a))),
    )
    W, b = fit_softmax(Xtr, ytr, l2)
    nn_test = predict_softmax(Xte, W, b)

    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "_ripeness"
    out = REPO_ROOT / "reports" / "quality" / run_id
    out.mkdir(parents=True, exist_ok=True)
    np.savez(out / "head.npz", mean=mean, scale=scale, W=W, b=b, classes=np.array(CLASSES))
    m = {
        "run_id": run_id,
        "dataset": "Laboro Tomato (laboro_tomato.zip, CC BY-NC-SA 4.0)",
        "samples": {"train": int(len(d["train_y"])), "test": int(len(d["test_y"]))},
        "class_counts_test": np.bincount(d["test_y"], minlength=3).tolist(),
        "classes": CLASSES,
        "colour_params_tuned_on_train": prm.__dict__,
        "colour_train_macro_f1": round(f1_train, 4),
        "colour_realistic_test": report(d["test_y"], col_test, d["test_big"]),
        "colour_ideal_mask_test": report(d["test_y"], col_ideal, d["test_big"]),
        "mobilenet_head_test": report(d["test_y"], nn_test, d["test_big"]),
        "mobilenet_head_l2": l2,
    }
    (out / "metrics.json").write_text(json.dumps(m, indent=2), "utf-8")
    write_provenance(
        out,
        {"colour_grid": "see evaluate.tune_colour", "breaker_min": 0.02},
        [LABORO / "laboro_tomato.zip", MODEL],
    )
    (out.parent / "LATEST").write_text(run_id, "utf-8")
    (out / "production_path_check.json").write_text(json.dumps(production_path_check(), indent=2), "utf-8")
    return out


def production_path_check(min_side: int = 16) -> dict:
    """Run ripeness.assess() (the code the app runs) on full-resolution box crops of every TEST tomato."""
    from maaru.quality import ripeness

    ripeness.run_metrics.cache_clear()
    ripeness._net.cache_clear()
    d = json.loads((LABORO / "laboro_tomato" / "annotations" / "test.json").read_text(encoding="utf-8"))
    cats = {c["id"]: c["name"][2:] for c in d["categories"]}
    imgs = {i["id"]: i for i in d["images"]}
    by: dict[int, list] = {}
    for a in d["annotations"]:
        by.setdefault(a["image_id"], []).append(a)
    y, p = [], []
    for iid, anns in by.items():
        im = cv2.imread(str(LABORO / "laboro_tomato" / "test" / imgs[iid]["file_name"]))
        if im is None:
            continue
        for a in anns:
            x, yy, w, h = map(int, a["bbox"])
            if w < min_side or h < min_side:
                continue
            r = ripeness.assess(im[yy : yy + h, x : x + w])
            y.append(CLASSES.index(cats[a["category_id"]]))
            p.append(CLASSES.index(r["band"]) if r.get("stage") else -1)  # -1 = app refused (retake)
    y, p = np.array(y), np.array(p)
    ans = p >= 0
    return {
        "what": "ripeness.assess() on full-resolution box crops of every TEST tomato",
        "n": int(len(y)),
        "answered_share": round(float(ans.mean()), 4),
        "band_accuracy_when_answered": round(float((y[ans] == p[ans]).mean()), 4),
        "macro_f1_when_answered": round(_f1(y[ans], p[ans]), 4),
        "confusion_rows_true_cols_pred": _confusion(y[ans], p[ans]).tolist(),
        "refused_by_true_class": np.bincount(y[~ans], minlength=3).tolist(),
        "classes": CLASSES,
    }
