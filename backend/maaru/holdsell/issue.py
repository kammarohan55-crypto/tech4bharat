"""Weekly F17 release (protocol §6-§9): live outlook + evidence per crop, written to reports/storage/<run>/.

Fits the frozen spec on rows whose sale window ended before the issue (and, until the lockbox is opened, on
development rows only), calibrates the bands from matured out-of-sample predictions of the development run,
and attaches evidence computed by code: family attributions (LightGBM pred_contrib), analog years and base
rates. Slices are 'enabled' only where reports/storage/LATEST_GATES says the pre-registered gates passed.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

import lightgbm as lgb
import numpy as np
import pandas as pd

from maaru.backtest.provenance import write_provenance
from maaru.data.crops import storage_crops
from maaru.holdsell import DEV_END, INDEX, PRICES, REPORTS
from maaru.holdsell import analogs as A
from maaru.holdsell.model import PARAMS
from maaru.holdsell.targets import QUANTILES, b1_table, predict_b1

FAMILY_OF = {
    "pos52": "price",
    "ret4": "price",
    "ret13": "price",
    "ret26": "price",
    "vol13": "price",
    "yoy": "price",
    "b1_q50": "season",
    "isow_sin": "season",
    "isow_cos": "season",
    "sw_dep": "rain",
    "ne_dep": "rain",
    "rain_0_12_dep": "rain",
    "rain_12_24_dep": "rain",
    "water_frac": "water",
    "water_anom": "water",
    "water_sowing": "water",
    "msp_gap": "msp",
    "msp_yoy": "msp",
}
SOURCES = {
    "price": "S3b data.gov.in (Karnataka mandis)",
    "season": "S3b history, training years only",
    "rain": "S6 ERA5 via Open-Meteo",
    "water": "S20 NWDP reservoirs",
    "msp": "S23 CACP",
}


def _lockbox_open() -> bool:
    return (REPORTS / "LOCKBOX_OPENED").exists()


def _cal_offsets(dev_pred: pd.DataFrame, t: pd.Timestamp) -> dict:
    """Normalised CQR offsets per h from matured development predictions in the 3 years before t."""
    from maaru.holdsell.calibrate import BANDS, CAL_YEARS, _scale

    hist = dev_pred[(dev_pred["target_end"] < t) & (dev_pred["issue"] >= t - pd.DateOffset(years=CAL_YEARS))]
    off = {}
    for h, hh in hist.dropna(subset=["y"]).groupby("h"):
        s = _scale(hh)
        off[int(h)] = {}
        for lo, hi, level in BANDS:
            e = np.maximum(hh[lo] - hh["y"], hh["y"] - hh[hi]).to_numpy() / s
            n = len(e)
            off[int(h)][(lo, hi)] = (
                float(np.quantile(e, min(1.0, np.ceil((n + 1) * level) / n))) if n >= 30 else 0.0
            )
    return off


def _family_text(fam: str, row: pd.Series, contrib: float) -> str:
    sign = "pushes the outlook up" if contrib > 0 else "pushes the outlook down"
    if fam == "water" and pd.notna(row.get("water_frac")):
        a = row.get("water_anom")
        return (
            f"Reservoirs feeding this crop's districts hold {100 * row['water_frac']:.0f}% of their "
            f"largest storage seen so far"
            + (f", {100 * a:+.0f} points vs the 10-year median for this week" if pd.notna(a) else "")
            + f"; associated with prices: {sign}."
        )
    if fam == "rain" and pd.notna(row.get("sw_dep")):
        return (
            f"Southwest monsoon in this crop's districts: {100 * row['sw_dep']:+.0f}% vs the previous "
            f"20 years; associated with prices: {sign}."
        )
    if fam == "msp" and pd.notna(row.get("msp_gap")):
        return f"Market index is {100 * (np.exp(row['msp_gap']) - 1):+.0f}% vs the latest MSP; {sign}."
    if fam == "price" and pd.notna(row.get("pos52")):
        return f"Price is {100 * (np.exp(row['pos52']) - 1):+.0f}% vs its 52-week median; {sign}."
    if fam == "season":
        return f"The usual seasonal pattern for this time of year {sign}."
    return f"{fam}: {sign}."


def release(features: list[str], monotone: dict, model_run: str, log=print) -> str:
    from maaru.holdsell import run as R

    rows = R.feature_rows()
    idx = pd.read_parquet(INDEX)
    dev_pred = pd.read_parquet(REPORTS / model_run / "predictions.parquet")
    gates_p = REPORTS / "LATEST_GATES"
    gates = (
        json.loads((REPORTS / gates_p.read_text().strip() / "gates.json").read_text())
        if gates_p.exists()
        else {}
    )
    reg = {c["key"]: c for c in storage_crops()}
    crops = {}
    mono = [int(monotone.get(f, 0)) for f in features]
    for crop, g in idx.dropna(subset=["log_index"]).groupby("crop"):
        if crop not in rows["crop"].unique():
            continue
        last_week = g["week"].max()
        t = last_week + pd.Timedelta(days=7)
        live = rows[(rows["crop"] == crop) & (rows["issue"] == t)].copy()
        train = rows[(rows["target_end"] < t) & rows["y"].notna()]
        if not _lockbox_open():
            train = train[train["target_end"] <= pd.Timestamp(DEV_END)]
        if live.empty or train.empty:
            continue
        tab = b1_table(train)
        tr = predict_b1(train, tab).rename(columns={"q0.5": "b1_q50"})
        lv = predict_b1(live, tab).rename(columns={"q0.5": "b1_q50"})
        P, contrib50 = [], None
        for q in QUANTILES:
            m = lgb.LGBMRegressor(alpha=q, monotone_constraints=mono, **PARAMS)
            m.fit(tr[features], tr["y"], categorical_feature=["crop_code"])
            P.append(m.predict(lv[features]))
            if q == 0.5:
                contrib50 = m.predict(lv[features], pred_contrib=True)[:, :-1]
        P = np.sort(np.column_stack(P), axis=1)
        off = _cal_offsets(dev_pred[dev_pred["crop"] == crop], t) if not dev_pred.empty else {}
        vol = lv["vol13"].to_numpy()
        base_log = float(lv["base_log"].iloc[0])
        windows = []
        for i, (_, r) in enumerate(lv.iterrows()):
            q = dict(zip([f"q{x:g}" for x in QUANTILES], P[i], strict=True))
            for (lo, hi), o in off.get(int(r["h"]), {}).items():
                s = vol[i] if np.isfinite(vol[i]) and vol[i] > 0 else 1.0
                q[lo], q[hi] = q[lo] - o * s, q[hi] + o * s
            qs = np.sort([q[k] for k in ("q0.1", "q0.25", "q0.5", "q0.75", "q0.9")])
            prices = np.exp(base_log + qs)
            windows.append(
                {
                    "h": int(r["h"]),
                    "window_start": r["window_start"].date().isoformat(),
                    "window_end": r["target_end"].date().isoformat(),
                    "days_to_window": int((r["window_start"] - t).days),
                    **{
                        k: round(float(v), 0)
                        for k, v in zip(("p10", "p25", "p50", "p75", "p90"), prices, strict=True)
                    },
                }
            )
        # evidence: family attribution on the median model (first horizon row), analogs, base rates
        fam: dict[str, float] = {}
        for f, v in zip(features, contrib50.mean(axis=0), strict=True):
            fam[FAMILY_OF.get(f, "other")] = fam.get(FAMILY_OF.get(f, "other"), 0.0) + float(v)
        total = sum(abs(v) for v in fam.values()) or 1.0
        drivers = [
            {
                "family": k,
                "share": round(abs(v) / total, 3),
                "direction": "up" if v > 0 else "down",
                "text": _family_text(k, lv.iloc[0], v),
                "source": SOURCES.get(k, ""),
            }
            for k, v in sorted(fam.items(), key=lambda x: -abs(x[1]))
            if abs(v) / total >= 0.02
        ][:3]
        feats_one = rows[rows["h"] == rows["h"].min()].drop_duplicates(["crop", "issue"])
        an = A.find(feats_one, crop, t)
        an["analogs"] = A.outcomes(an.get("analogs", []), crop, rows)
        brs = {str(w["h"]): A.base_rate(crop, t, w["h"], rows) for w in windows}
        hist = g[g["week"] >= last_week - pd.Timedelta(weeks=104)]
        msp = None
        mp = pd.read_parquet(PRICES.parent / "msp.parquet")
        mp = mp[(mp["crop"] == crop) & (mp["available_at"] <= t)].dropna(subset=["msp_inr_per_q"])
        if not mp.empty and reg[crop].get("cacp_msp_names"):
            mp = mp[mp["cacp_name"] == reg[crop]["cacp_msp_names"][0]].sort_values("crop_year")
            if not mp.empty:
                msp = {
                    "crop_year": mp.iloc[-1]["crop_year_label"],
                    "price": float(mp.iloc[-1]["msp_inr_per_q"]),
                }
        oor = float(
            np.mean(
                [
                    (lv[f].iloc[0] < train[f].quantile(0.01)) or (lv[f].iloc[0] > train[f].quantile(0.99))
                    for f in features
                    if pd.notna(lv[f].iloc[0]) and train[f].notna().any()
                ]
            )
        )
        crops[crop] = {
            "kn": reg[crop]["kn"],
            "base_week": last_week.date().isoformat(),
            "base_price": round(float(np.exp(base_log)), 0),
            "windows": windows,
            "slices": {str(w["h"]): gates.get(crop, {}).get(str(w["h"]), "research") for w in windows},
            "history": [
                {"week": w.date().isoformat(), "price": round(float(np.exp(v)), 0)}
                for w, v in zip(hist["week"], hist["log_index"], strict=True)
            ],
            "msp": msp,
            "guards": ["out_of_range"] if oor > 0.10 else [],
            "evidence": {
                "drivers": drivers,
                "analogs": json.loads(pd.Series([an]).to_json(orient="records", date_format="iso"))[0],
                "base_rates": brs,
            },
        }
        log(f"{crop}: issue {t.date()} base {np.exp(base_log):.0f}")
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "_release"
    out = REPORTS / run_id
    out.mkdir(parents=True, exist_ok=True)
    rel = {
        "issued_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "model_run": model_run,
        "features": features,
        "lockbox_opened": _lockbox_open(),
        "crops": crops,
    }
    (out / "release.json").write_text(json.dumps(rel, indent=1, default=str), "utf-8")
    write_provenance(out, {"kind": "release", "features": features, "model_run": model_run}, [PRICES, INDEX])
    (REPORTS / "LATEST_RELEASE").write_text(run_id, "utf-8")
    return run_id
