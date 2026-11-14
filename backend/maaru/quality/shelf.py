"""Days until fully red (USDA Red) from the current colour stage at the forecast temperature (F15).

Measured data only: days from mature-green to each USDA stage at 12/15/20/25/30 °C for three cultivars
(config/ripening_days.yaml, Sun et al. 2022, Sci Rep, Table 2). Remaining days = days(Red) −
days(current stage),
linearly interpolated in temperature; the range across cultivars is shown as low–high. Outside 12–30 °C
we clamp
to the measured edge and say so. Temperature is the village's forecast daily mean (Open-Meteo, no account),
cached like every other HTTP call. This is a ripening clock, not a spoilage prediction: after Red,
quality loss
depends on handling, and we have no sourced number for that at ambient temperature (field_pending).
"""

from __future__ import annotations

import time
from functools import lru_cache

import numpy as np
import yaml

from maaru.config import REPO_ROOT
from maaru.http import PoliteClient

FORECAST_REUSE_S = 3600  # reuse a village's forecast for an hour
_FORECASTS: dict = {}
TABLE = REPO_ROOT / "config" / "ripening_days.yaml"


@lru_cache(maxsize=1)
def table() -> dict:
    return yaml.safe_load(TABLE.read_text(encoding="utf-8"))


def days_to_red(stage: str, temp_c: float) -> dict:
    t = table()
    temps = np.array(t["temperatures_c"], float)
    labels = []
    tc = float(np.clip(temp_c, temps.min(), temps.max()))
    if tc != temp_c:
        labels.append(
            f"temperature {temp_c:.1f} °C is outside the measured {temps.min():g}–{temps.max():g} °C; "
            f"used {tc:g} °C"
        )
    if stage == "red":
        return {"low": 0.0, "mid": 0.0, "high": 0.0, "temp_c": temp_c, "labels": labels + _base_labels()}
    per = []
    for rows in t["cultivars"].values():
        d = np.array([rows[int(x)] for x in temps], float)  # temps x stages
        at = [float(np.interp(tc, temps, d[:, j])) for j in range(d.shape[1])]
        start = 0.0 if stage == "green" else at[t["stages"].index(stage)]
        per.append(max(at[-1] - start, 0.0))
    if stage == "green":
        labels.append("green counted as mature-green (day 0 of the study); immature green takes longer")
    return {
        "low": round(min(per), 1),
        "mid": round(float(np.median(per)), 1),
        "high": round(max(per), 1),
        "temp_c": temp_c,
        "labels": labels + _base_labels(),
    }


def _base_labels() -> list[str]:
    return [
        "measured on 3 Japanese cultivars (Sun et al. 2022); Kolar hybrids may differ",
        "time to full red colour, not time to spoilage",
    ]


def forecast_mean_temp(lat: float, lon: float, days: int = 3, client: PoliteClient | None = None) -> dict:
    """Mean of the next `days` daily (max+min)/2 temperatures at the village (Open-Meteo forecast API)."""
    src = yaml.safe_load((REPO_ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))["open_meteo"]
    key = (round(lat, 3), round(lon, 3), days)
    hit = _FORECASTS.get(key)
    if hit and time.monotonic() - hit[0] < FORECAST_REUSE_S:
        return hit[1]
    client = client or PoliteClient(min_interval=1.0, timeout=30, cache_dir=None)  # forecasts must be fresh
    r = client.get(
        src["forecast_url"],
        {
            "latitude": round(lat, 3),
            "longitude": round(lon, 3),
            "daily": "temperature_2m_max,temperature_2m_min",
            "timezone": "Asia/Kolkata",
            "forecast_days": days,
        },
    )
    d = r.json()["daily"]
    means = [(a + b) / 2 for a, b in zip(d["temperature_2m_max"], d["temperature_2m_min"], strict=True)]
    out = {
        "mean_c": round(sum(means) / len(means), 1),
        "dates": d["time"],
        "daily_mean_c": means,
        "source": "Open-Meteo forecast",
    }
    _FORECASTS[key] = (time.monotonic(), out)
    return out
