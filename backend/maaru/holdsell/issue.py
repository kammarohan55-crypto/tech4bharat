"""Weekly F17 release (protocol §6-§9): live outlook + evidence per crop, written to reports/storage/<run>/.

Fits the frozen spec on rows whose sale window ended before the issue (and, until the lockbox is opened, on
development rows only). Bands are calibrated exactly as in the backtest (calibrate.offsets on the development
run's RAW out-of-sample predictions, pooled over crops per horizon, last CAL_YEARS years, vol13-scaled).
Evidence is computed by code: driver families (LightGBM pred_contrib) shown only when they pass the §9 filter
(>= 2% share, same sign in the last 3 monthly models, sign agrees with the §5 prior given the observed value),
analog years and base rates. Slices are 'enabled' only where reports/storage/LATEST_GATES says the
pre-registered gates passed.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

import lightgbm as lgb
import numpy as np
import pandas as pd

from maaru.backtest.provenance import write_provenance
from maaru.data.crops import storage_crops
from maaru.holdsell import DEV_END, INDEX, KMV, PRICES, REPORTS
from maaru.holdsell import analogs as A
from maaru.holdsell.calibrate import CAL_YEARS, MIN_CAL, offsets
from maaru.holdsell.model import PARAMS, with_b1
from maaru.holdsell.targets import QUANTILES

# Model-structure inputs (which crop, which horizon) are not drivers: they are left out of the evidence.
STRUCTURE = {"h", "crop_code"}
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
    "arr_4w_anom": "arrivals",
    "arr_26w_anom": "arrivals",
}
SOURCES = {
    "price": "S3b data.gov.in (Karnataka mandis)",
    "season": "S3b history, training years only",
    "rain": "S6 ERA5 via Open-Meteo",
    "water": "S20 NWDP reservoirs",
    "msp": "S23 CACP",
    "arrivals": "S22 CEDA (Agmarknet arrivals)",
}
STABLE_MODELS = 3  # §9: same sign in the last 3 monthly models
STALE_DAYS = 28  # no outlook when the latest complete index week ended more than 4 weeks before the data


class ReleaseError(RuntimeError):
    pass


def _lockbox_open() -> bool:
    return (REPORTS / "LOCKBOX_OPENED").exists()


def publish_pointer(path: Path, run_id: str) -> None:
    """Readers see either complete archive across a restart."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", dir=path.parent, encoding="utf-8", delete=False) as tmp:
        tmp.write(run_id)
    try:
        Path(tmp.name).replace(path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def _cal_offsets(raw: pd.DataFrame, t: pd.Timestamp) -> dict:
    """Per h: the offsets calibrate.apply would use at cutoff t (matured raw predictions, last CAL_YEARS)."""
    hist = raw[(raw["target_end"] < t) & (raw["cutoff"] >= t - pd.DateOffset(years=CAL_YEARS))].dropna(
        subset=["y"]
    )
    return {int(h): offsets(hh) for h, hh in hist.groupby("h") if len(hh) >= MIN_CAL}


def _family_values(fam: str, row: pd.Series) -> dict:
    """Observed driver values behind a family card (numbers only; the UI phrases them in Kannada/English)."""
    pct = lambda x: round(100 * float(x), 1)  # noqa: E731
    if fam == "water" and pd.notna(row.get("water_frac")):
        a = row.get("water_anom")
        return {"storage_pct": pct(row["water_frac"]), "anomaly_pts": pct(a) if pd.notna(a) else None}
    if fam == "rain" and pd.notna(row.get("sw_dep")):
        return {
            "sw_dep_pct": pct(row["sw_dep"]),
            "ne_dep_pct": pct(row["ne_dep"]) if pd.notna(row.get("ne_dep")) else None,
        }
    if fam == "msp" and pd.notna(row.get("msp_gap")):
        return {"vs_msp_pct": pct(np.exp(row["msp_gap"]) - 1)}
    if fam == "price" and pd.notna(row.get("pos52")):
        return {"vs_52w_pct": pct(np.exp(row["pos52"]) - 1)}
    if fam == "price" and pd.notna(row.get("ret13")):  # sparse index: 52-week median not available
        return {"vs_13w_pct": pct(np.exp(row["ret13"]) - 1)}
    if fam == "arrivals" and pd.notna(row.get("arr_4w_anom")):
        return {"arrivals_4w_pct": pct(np.exp(row["arr_4w_anom"]) - 1)}
    return {}


def _family_text(fam: str, v: dict, up: bool) -> str:
    """English fallback sentence (the UI uses kn/en templates from strings.ts with the same values)."""
    sign = "pushes the outlook up" if up else "pushes the outlook down"
    if fam == "water" and v:
        a = v.get("anomaly_pts")
        return (
            f"Reservoirs feeding this crop's districts hold {v['storage_pct']:.0f}% of their largest storage "
            "seen "
            "so far"
            + (f", {a:+.0f} points vs the 10-year median for this week" if a is not None else "")
            + f"; associated with prices: {sign}."
        )
    if fam == "rain" and v:
        return (
            f"Southwest monsoon in this crop's districts: {v['sw_dep_pct']:+.0f}% vs the previous 20 years; "
            f"associated with prices: {sign}."
        )
    if fam == "msp" and v:
        return f"Market index is {v['vs_msp_pct']:+.0f}% vs the latest MSP; {sign}."
    if fam == "price" and v.get("vs_52w_pct") is not None:
        return f"Price is {v['vs_52w_pct']:+.0f}% vs its 52-week median; {sign}."
    if fam == "price" and v.get("vs_13w_pct") is not None:
        return f"Price is {v['vs_13w_pct']:+.0f}% vs 13 weeks ago; {sign}."
    if fam == "arrivals" and v:
        return (
            f"Karnataka arrivals over the last 4 weeks: {v['arrivals_4w_pct']:+.0f}% "
            "vs the previous 5 years; "
            f"{sign}."
        )
    return f"The usual seasonal pattern for this time of year {sign}."


def _fits(rows: pd.DataFrame, features: list[str], t: pd.Timestamp, cache: dict) -> tuple[list, pd.DataFrame]:
    """The 5 quantile models trained on rows matured before t (cached: one pooled model serves all crops)."""
    if t in cache:
        return cache[t]
    train = rows[(rows["target_end"] < t) & rows["y"].notna()]
    if not _lockbox_open():
        train = train[train["target_end"] <= pd.Timestamp(DEV_END)]
    if train.empty:
        cache[t] = ([], train)
        return cache[t]
    tr, _ = with_b1(train, train.iloc[:0])
    models = []
    for q in QUANTILES:
        m = lgb.LGBMRegressor(alpha=q, **PARAMS)
        m.fit(tr[features], tr["y"], categorical_feature=["crop_code"])
        models.append(m)
    cache[t] = (models, tr)  # training rows as fitted (with the leave-one-year-out b1_q50)
    return cache[t]


def _family_contrib(model, X: pd.DataFrame, features: list[str]) -> dict[str, float]:
    c = model.predict(X[features], pred_contrib=True)[:, :-1].mean(axis=0)
    fam: dict[str, float] = {}
    for f, v in zip(features, c, strict=True):
        if f in STRUCTURE:
            continue
        k = FAMILY_OF.get(f, f)
        fam[k] = fam.get(k, 0.0) + float(v)
    return fam


def _prior_agrees(
    fam: str, contrib: float, row: pd.Series, train: pd.DataFrame, features: list[str], monotone: dict
) -> bool:
    """§9 / v1.1: for families with a §5 prior, the contribution's sign must match
    prior x (value - training median)
    for the family's driver(s). Families without a prior (price, season) pass."""
    signs = []
    for f in features:
        if FAMILY_OF.get(f) != fam or not monotone.get(f) or pd.isna(row.get(f)):
            continue
        dev = float(row[f]) - float(train[f].median())
        if dev != 0:
            signs.append(np.sign(monotone[f] * dev))
    if not signs:
        return fam not in {FAMILY_OF.get(f) for f in monotone}
    expected = np.sign(np.sum(signs))
    return expected == 0 or np.sign(contrib) == expected


def _complete_weeks(g: pd.DataFrame, last_date: pd.Timestamp) -> pd.DataFrame:
    """Only ISO weeks whose Sunday is on or before the latest price date (a partial week is never a base)."""
    return g[g["week"] + pd.Timedelta(days=6) <= last_date]


SERIES = ("ets", "chronos2", "timesfm")


def _live_series(name: str, live: pd.DataFrame) -> np.ndarray:
    from maaru.holdsell import series_models as S

    fp = {"ets": S.ets_fp, "chronos2": S.chronos_fp, "timesfm": S.timesfm_fp}[name]
    out = fp(None, live, first_monday_only=False)
    return out[[f"q{x:g}" for x in QUANTILES]].to_numpy(dtype=float)


def accuracy(model_run: str, rows: pd.DataFrame, crop: str, past_h: int = 3, *, predictions=None) -> dict:
    """How the published spec did in development (first-Monday issues): typical error and how often the usual
    range held the real price, per horizon; plus 3 years of past_h-month forecasts vs what happened."""
    p = (
        predictions
        if predictions is not None
        else pd.read_parquet(REPORTS / model_run / "predictions.parquet")
    )
    p = p[(p["crop"] == crop) & (p["issue"].dt.day <= 7)].dropna(subset=["y", "q0.5"])
    if p.empty:
        return {}
    by_h = {}
    for h, g in p.groupby("h"):
        cov = float(((g["y"] >= g["q0.1"]) & (g["y"] <= g["q0.9"])).mean())
        by_h[str(int(h))] = {
            "n": int(len(g)),
            "typical_error_pct": round(100 * float(np.abs(g["y"] - g["q0.5"]).mean()), 1),
            "range_held_of_10": int(round(10 * cov)),
            "first_year": int(g["issue"].dt.year.min()),
            "last_year": int(g["issue"].dt.year.max()),
        }
    hh = past_h if past_h in p["h"].unique() else int(p["h"].min())
    q = p[p["h"] == hh].merge(
        rows[["crop", "issue", "h", "base_log", "window_start"]], on=["crop", "issue", "h"]
    )
    q = q[q["issue"] >= q["issue"].max() - pd.DateOffset(years=3)].sort_values("issue")
    past = []
    for _, r in q.iterrows():
        past.append(
            {
                "date": (r["window_start"] + pd.Timedelta(days=14)).date().isoformat(),
                "forecast": round(float(np.exp(r["base_log"] + r["q0.5"])), 0),
                "low": round(float(np.exp(r["base_log"] + r["q0.1"])), 0),
                "high": round(float(np.exp(r["base_log"] + r["q0.9"])), 0),
                "actual": round(float(np.exp(r["base_log"] + r["y"])), 0),
            }
        )
    return {"by_h": by_h, "past_h": int(hh), "past": past}


def release(
    features: list[str],
    monotone: dict,
    model_run: str,
    log=print,
    *,
    kind: str = "lgbm",
    driver_features: list[str] | None = None,
    components: list[str] | None = None,
    weekly: dict | None = None,
    feedback: dict | None = None,
    live_residuals: list[dict] | None = None,
) -> str:
    """kind: 'lgbm' (features = its inputs), one of SERIES, or 'ensemble' (components = lgbm/series names,
    weights = the run's latest development weights per horizon). Evidence cards come from the LightGBM spec
    (driver_features), labelled as associations."""
    from maaru.holdsell import run as R

    driver_features = driver_features or (features if kind == "lgbm" else None)
    if not driver_features:
        raise ReleaseError("driver_features (the LightGBM spec behind the evidence cards) is required")
    ens_w = None
    if kind == "ensemble":
        w = pd.read_csv(REPORTS / model_run / "ensemble_weights.csv", parse_dates=["cutoff"])
        w = w[w["cutoff"] == w["cutoff"].max()]
        ens_w = {int(h): dict(zip(g["component"], g["weight"], strict=True)) for h, g in w.groupby("h")}

    idx = pd.read_parquet(INDEX)
    last_date = pd.read_parquet(KMV if KMV.exists() else PRICES, columns=["date"])["date"].max()
    complete_through = pd.Timestamp(weekly["observed_on"]) - pd.Timedelta(days=1) if weekly else last_date
    idx = _complete_weeks(idx.dropna(subset=["log_index"]), complete_through)
    rows = R.feature_rows()
    if rows["issue"].max() < idx["week"].max() + pd.Timedelta(days=7):  # cache older than the index: rebuild
        log("feature cache is older than the price index: rebuilding features")
        rows = R.feature_rows(refresh=True)
    from maaru.holdsell import live as tracking

    baseline = tracking.baselines(rows, pd.Timestamp(weekly["week"])) if weekly else {}
    controls = feedback or {}
    raw_p = REPORTS / model_run / "predictions_raw.parquet"
    if not raw_p.exists():
        raise ReleaseError(f"{model_run} has no predictions_raw.parquet (re-run it with the current code)")
    raw = pd.read_parquet(raw_p)
    if live_residuals:
        # Raw predictions and outcomes share the log-price origin within each row.
        recent = pd.DataFrame(live_residuals)
        for column in ("cutoff", "target_end"):
            recent[column] = pd.to_datetime(recent[column])
        raw = pd.concat([raw, recent], ignore_index=True)
    calibrated = pd.read_parquet(raw_p.with_name("predictions.parquet"))
    gates_p = REPORTS / "LATEST_GATES"
    gate_file = REPORTS / gates_p.read_text().strip() / "gates.json" if gates_p.exists() else None
    gates = json.loads(gate_file.read_text()) if gate_file else {}
    reg = {c["key"]: c for c in storage_crops()}
    wsrc = pd.read_csv(REPORTS / "data" / "district_weights.csv").groupby("crop")["weights_source"].first()
    cache: dict = {}
    crops = {}
    stale: dict[str, str] = {}
    for crop, g in idx.groupby("crop"):
        if crop not in rows["crop"].unique():
            continue
        last_week = g["week"].max()
        if weekly and last_week.date().isoformat() != weekly["base_week"]:
            stale[crop] = last_week.date().isoformat()
            log(f"{crop}: no index for the weekly issue; last observation {last_week.date()}")
            continue
        if last_week + pd.Timedelta(days=6) < last_date - pd.Timedelta(days=STALE_DAYS):
            stale[crop] = last_week.date().isoformat()  # too few reporting markets lately: no outlook
            log(f"{crop}: no recent index (last complete week {last_week.date()}): no outlook")
            continue
        t = last_week + pd.Timedelta(days=7)
        live = rows[(rows["crop"] == crop) & (rows["issue"] == t)].copy()
        models, train = _fits(rows, driver_features, t, cache)
        if live.empty or not models:
            continue
        _, lv = with_b1(train, live)
        P_lgbm = np.sort(np.column_stack([m.predict(lv[driver_features]) for m in models]), axis=1)
        if kind == "lgbm":
            P = P_lgbm
        elif kind in SERIES:
            P = _live_series(kind, lv)
        else:  # ensemble
            parts = {c: (P_lgbm if c == "lgbm" else _live_series(c, lv)) for c in components or []}
            P = np.zeros_like(P_lgbm)
            for i, h in enumerate(lv["h"].astype(int)):
                wh = ens_w.get(h) or {c: 1 / len(parts) for c in parts}
                P[i] = sum(wh.get(c, 0.0) * parts[c][i] for c in parts)
        P = np.sort(P, axis=1)
        if not np.isfinite(P).all():
            log(f"{crop}: the {kind} forecast is missing for some horizons: no outlook")
            continue
        off = _cal_offsets(raw, t)
        vol = lv["vol13"].to_numpy(dtype=float)
        base_log = float(lv["base_log"].iloc[0])
        windows = []
        for i, (_, r) in enumerate(lv.iterrows()):
            q = dict(zip([f"q{x:g}" for x in QUANTILES], P[i], strict=True))
            s = vol[i] if np.isfinite(vol[i]) and vol[i] > 0 else float(np.nanmedian(raw["vol13"]))
            h = int(r["h"])
            state = controls.get(f"{crop}/{h}")
            corrections = off.get(h, {})
            if state and corrections:
                history = raw[
                    (raw["h"] == h)
                    & (raw["target_end"] < t)
                    & (raw["cutoff"] >= t - pd.DateOffset(years=CAL_YEARS))
                ].dropna(subset=["y"])
                corrections = offsets(history, (1 - state["alpha80"], 1 - state["alpha50"]))
            for (lo, hi), o in corrections.items():
                q[lo], q[hi] = q[lo] - o * s, q[hi] + o * s
            qs = tracking.nested(q) if weekly else np.sort([q[f"q{x:g}"] for x in QUANTILES])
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
            if weekly:
                windows[-1]["raw_log_prices"] = (base_log + P[i]).tolist()
                windows[-1]["calibration_scale"] = float(s)
                windows[-1].update(b1=baseline[crop, h], lightgbm=tracking.price_vector(base_log + P_lgbm[i]))
        # evidence: driver families on the median model, kept only if they pass the §9 filter
        fam_now = _family_contrib(models[QUANTILES.index(0.5)], lv, driver_features)
        history = []
        for k in range(1, STABLE_MODELS):
            tk = t - pd.DateOffset(months=k)
            mk, trk = _fits(rows, driver_features, tk, cache)
            if mk:
                _, lvk = with_b1(trk, live)
                history.append(_family_contrib(mk[QUANTILES.index(0.5)], lvk, driver_features))
        total = sum(abs(v) for v in fam_now.values()) or 1.0
        drivers = []
        for k, v in sorted(fam_now.items(), key=lambda x: -abs(x[1])):
            share = abs(v) / total
            stable = len(history) == STABLE_MODELS - 1 and all(
                np.sign(hh.get(k, 0.0)) == np.sign(v) for hh in history
            )
            if (
                share < 0.02
                or not stable
                or not _prior_agrees(k, v, lv.iloc[0], train, driver_features, monotone)
            ):
                continue
            vals = _family_values(k, lv.iloc[0])
            drivers.append(
                {
                    "family": k,
                    "share": round(share, 3),
                    "direction": "up" if v > 0 else "down",
                    "values": vals,
                    "text": _family_text(k, vals, v > 0),
                    "source": SOURCES.get(k, ""),
                    "weights_source": wsrc.get(crop) if k in ("rain", "water") else None,
                }
            )
        drivers = drivers[:3]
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
        checks = [
            (lv[f].iloc[0] < train[f].quantile(0.01)) or (lv[f].iloc[0] > train[f].quantile(0.99))
            for f in driver_features
            if pd.notna(lv[f].iloc[0]) and train[f].notna().any()
        ]
        oor = float(np.mean(checks)) if checks else 0.0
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
            "accuracy": accuracy(model_run, rows, crop, predictions=calibrated),
            "guards": ["out_of_range"] if oor > 0.10 else [],
            "evidence": {
                "drivers": drivers,
                "analogs": json.loads(pd.Series([an]).to_json(orient="records", date_format="iso"))[0],
                "base_rates": brs,
            },
        }
        if weekly:
            from datetime import datetime as dt

            from maaru.holdsell.public_context import IST, policy_guards

            crops[crop]["guards"] += policy_guards(crop, dt.fromisoformat(weekly["week"]).replace(tzinfo=IST))
            for w in windows:
                if controls.get(f"{crop}/{w['h']}", {}).get("disabled"):
                    crops[crop]["slices"][str(w["h"])] = "research"
            choice = tracking.seasonal_choice(crop, t.date(), crops[crop]["base_price"], windows)
            if choice is not None:
                crops[crop]["v4_seasonal"] = choice
        try:  # plain-language "why" (Gemini phrases code numbers; number guard; None -> templates only)
            from maaru.holdsell import explain_llm as X

            entry = crops[crop]
            entry["evidence"]["explanation"] = X.explain(
                X.pack_from_release(entry, crop, (entry.get("accuracy") or {}).get("by_h"))
            )
        except Exception as exc:  # noqa: BLE001 - an explanation failure never blocks the outlook
            log(f"{crop}: explanation skipped ({type(exc).__name__})")
        log(f"{crop}: issue {t.date()} base {np.exp(base_log):.0f}")
    if not crops:
        raise ReleaseError("no crop has a live issue row: nothing published (LATEST_RELEASE unchanged)")
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "_release"
    out = REPORTS / run_id
    out.mkdir(parents=True, exist_ok=False)
    rel = {
        "issued_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "model_run": model_run,
        "kind": kind,
        "components": components,
        "features": driver_features,
        "lockbox_opened": _lockbox_open(),
        "price_data_to": last_date.date().isoformat(),
        "stale": stale,
        "crops": crops,
    }
    if weekly:
        rel["weekly_refresh"] = weekly
    (out / "release.json").write_text(json.dumps(rel, indent=1, default=str, allow_nan=False), "utf-8")
    inputs = R.run_inputs()
    if weekly:
        from maaru.holdsell.series_models import CHRONOS_DIR, TIMESFM_DIR

        inputs += [KMV.parent / "source.json"]
        if gate_file:
            inputs.append(gate_file)
        inputs += [
            p / name for p in (CHRONOS_DIR, TIMESFM_DIR) for name in ("config.json", "model.safetensors")
        ]
        names = (
            "data_snapshot.json",
            "predictions_raw.parquet",
            "predictions.parquet",
            "ensemble_weights.csv",
            "summary_forecast.json",
            "config.yaml",
        )
        inputs.extend(REPORTS / model_run / name for name in names)
    write_provenance(
        out,
        {"kind": "release", "model": kind, "features": driver_features, "model_run": model_run},
        inputs,
    )
    if weekly:
        publish_pointer(REPORTS / "live" / (weekly["week"] + ".txt"), run_id)
    publish_pointer(REPORTS / "LATEST_RELEASE", run_id)
    return run_id
