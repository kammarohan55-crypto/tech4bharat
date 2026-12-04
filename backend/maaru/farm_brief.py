"""Dated mandi observations, local forecasts and reviewed IMD notices for the Farm Brief."""

from __future__ import annotations

import math
import time
from datetime import date, datetime, timedelta
from functools import lru_cache
from threading import Lock
from zoneinfo import ZoneInfo

import pandas as pd
import yaml

from maaru.config import REPO_ROOT, get_assumption
from maaru.data import imd_refresh
from maaru.http import HttpError, PoliteClient

INDIA = ZoneInfo("Asia/Kolkata")
CONFIG = REPO_ROOT / "config" / "farm_brief.yaml"
PRICE_UNIT = "INR/quintal"  # The Agmarknet historical feed reports this unit.
SERIES = ["district", "market", "variety", "grade"]
WEATHER_VARIABLES = ("precipitation_probability_max", "precipitation_sum")
WEATHER_DAYS = 2  # Today and tomorrow, in Karnataka local time.
WEATHER_CACHE_SECONDS = 3600  # Match the existing village weather forecast's reuse window.
_weather_lock = Lock()


@lru_cache(maxsize=1)
def _config() -> dict:
    return yaml.safe_load(CONFIG.read_text(encoding="utf-8"))


def _copy(en: str, kn: str) -> dict:
    return {"en": en, "kn": kn}


def _item(kind: str, status: str, title: dict, summary: dict, *source_ids: str, **fields) -> dict:
    return {
        "kind": kind,
        "status": status,
        "title": title,
        "summary": summary,
        "date": None,
        "sources": [{"id": source_id, **_config()["sources"][source_id]} for source_id in source_ids],
        **fields,
    }


def _reports(frame: pd.DataFrame, commodity: str, market: str | None, district: str | None, today: date):
    rows = frame[frame["commodity"].str.casefold() == commodity.casefold()]
    if market:
        rows = rows[rows["market"].str.casefold() == market.casefold()]
    if district:
        rows = rows[rows["district"].str.casefold() == district.casefold()]
    rows = rows[
        (rows["date"] < pd.Timestamp(today))
        & (rows["source"] == "S3b")
        & (rows["modal_price"] > 0)
        & (rows["modal_price"] < math.inf)
    ].dropna(subset=SERIES)
    rows = rows[(rows[SERIES] != "").all(axis=1)].copy()
    # The live board has a fixed unit. If rows explicitly carry a unit, reject incompatible records.
    if "unit" in rows.columns:
        rows = rows[rows["unit"] == PRICE_UNIT]
    if rows.empty:
        return None, None

    # Choose the most recent series, preferring one with a comparison on a date tie.
    # Ignore ambiguous duplicate reports for a series and day.
    report_key = [*SERIES, "date"]
    unique = rows.groupby(report_key)["modal_price"].transform("nunique") == 1
    rows = rows[unique].drop_duplicates(report_key)
    rows = rows.assign(_matched=rows.groupby(SERIES)["date"].transform("size") > 1)
    rows = rows.sort_values(["date", "_matched", *SERIES], ascending=[False, False, True, True, True, True])
    if rows.empty:
        return None, None
    latest = rows.iloc[0]
    earlier = rows[rows[SERIES].eq(latest[SERIES]).all(axis=1)].iloc[1:]
    return latest, earlier.iloc[0] if not earlier.empty else None


def _number(n: float) -> str:
    return f"{n:,.2f}".rstrip("0").rstrip(".")


def _report(row: pd.Series) -> dict:
    return {
        "date": row["date"].date().isoformat(),
        "modal_price": float(row["modal_price"]),
        "source": row["source"],
    }


def _price_item(frame, commodity, market, district, today, fetched_at, refresh_complete) -> dict:
    title = _copy("Mandi price", "ಮಂಡಿ ಬೆಲೆ")
    metadata = {"fetched_at": fetched_at, "refresh_complete": refresh_complete}
    if frame is None:
        return _item(
            "price",
            "unavailable",
            title,
            _copy("The price board is temporarily unavailable.", "ಬೆಲೆ ಪಟ್ಟಿ ಸದ್ಯಕ್ಕೆ ಲಭ್ಯವಿಲ್ಲ."),
            **metadata,
        )
    latest, previous = _reports(frame, commodity, market, district, today)
    if latest is None:
        return _item(
            "price",
            "missing",
            title,
            _copy("No completed-day price report for this selection.", "ಈ ಆಯ್ಕೆಗೆ ಪೂರ್ಣ ದಿನದ ಬೆಲೆ ವರದಿ ಲಭ್ಯವಿಲ್ಲ."),
            "S3b",
            **metadata,
        )

    latest_report = _report(latest)
    name, variety, grade = (latest[key] for key in ("market", "variety", "grade"))
    price = _number(latest_report["modal_price"])
    dated = latest_report["date"]
    days_old = (today - latest["date"].date()).days
    max_age = get_assumption("live_prices.max_price_age_days_for_advice").value
    status = "stale" if days_old > max_age else "current"
    en = f"{name} ({variety}, {grade}). ₹{price}/quintal on {dated}."
    kn = f"{name} ({variety}, {grade}). {dated} ರಂದು ಕ್ವಿಂಟಲ್‌ಗೆ ₹{price}."
    previous_report = None
    change = None
    if previous is None:
        en += " No earlier matching report."
        kn += " ಇದೇ ತಳಿ ಮತ್ತು ದರ್ಜೆಗೆ ಹಿಂದಿನ ವರದಿ ಲಭ್ಯವಿಲ್ಲ."
    else:
        previous_report = _report(previous)
        before = _number(previous_report["modal_price"])
        before_date = previous_report["date"]
        en += f" Previously ₹{before} on {before_date}."
        kn += f" {before_date} ರಂದು ₹{before} ಇತ್ತು."
        change = round(latest_report["modal_price"] - previous_report["modal_price"], 2)
    if refresh_complete is False:
        en += " Price feed incomplete."
        kn += " ಬೆಲೆಯ ದತ್ತಾಂಶ ಅಪೂರ್ಣವಾಗಿದೆ."

    return _item(
        "price",
        status,
        title,
        _copy(en, kn),
        "S3b",
        date=dated,
        district=latest["district"],
        market=name,
        variety=variety,
        grade=grade,
        unit=PRICE_UNIT,
        days_old=days_old,
        latest=latest_report,
        previous=previous_report,
        change=change,
        **metadata,
    )


@lru_cache(maxsize=1)
def _weather_client() -> PoliteClient:
    # Forecast requests contain a location and have a short life, so reuse them in memory only.
    return PoliteClient(min_interval=1.0, timeout=6.0, max_retries=0, cache_dir=None)


@lru_cache(maxsize=1)
def _weather_endpoint() -> str:
    sources = yaml.safe_load((REPO_ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))
    return sources["open_meteo"]["forecast_url"]


@lru_cache(maxsize=128)
def _forecast(lat: float, lon: float, today: date, _hour: int) -> tuple[list[dict], str]:
    result = _weather_client().get(
        _weather_endpoint(),
        {
            "latitude": lat,
            "longitude": lon,
            "daily": ",".join(WEATHER_VARIABLES),
            "timezone": INDIA.key,
            "forecast_days": WEATHER_DAYS,
        },
    )
    body = result.json()
    units = body["daily_units"]
    if units["precipitation_probability_max"] != "%" or units["precipitation_sum"] != "mm":
        raise ValueError("unexpected forecast units")
    daily = body["daily"]
    window = {(today + timedelta(days=offset)).isoformat() for offset in range(WEATHER_DAYS)}
    days = []
    for day, chance, mm in zip(daily["time"], *(daily[name] for name in WEATHER_VARIABLES), strict=True):
        if (
            day in window
            and chance is not None
            and mm is not None
            and 0 <= chance <= 100
            and 0 <= mm < math.inf
        ):
            days.append({"date": day, "precipitation_probability_max_pct": chance, "precipitation_mm": mm})
            window.remove(day)
    if not days:
        raise ValueError("no usable forecast in the brief window")
    return sorted(days, key=lambda day: day["date"]), result.fetched_at


def _weather_item(village, latitude, longitude, today) -> dict:
    title = _copy("Local weather", "ಸ್ಥಳೀಯ ಹವಾಮಾನ")
    if village:
        latitude, longitude = village.get("lat"), village.get("lon")
    if latitude is None or longitude is None:
        return _item(
            "weather",
            "missing",
            title,
            _copy("Choose your village for a local forecast.", "ಸ್ಥಳೀಯ ಮುನ್ಸೂಚನೆಗಾಗಿ ನಿಮ್ಮ ಊರನ್ನು ಆರಿಸಿ."),
        )
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        return _item("weather", "missing", title, _copy("Location is unavailable.", "ಸ್ಥಳದ ಮಾಹಿತಿ ಲಭ್ಯವಿಲ್ಲ."))
    try:
        # Serialize access to the shared polite client so concurrent requests respect its host interval.
        with _weather_lock:
            days, fetched_at = _forecast(
                round(latitude, 3), round(longitude, 3), today, int(time.monotonic() // WEATHER_CACHE_SECONDS)
            )
        issued = datetime.fromisoformat(fetched_at).astimezone(INDIA).date().isoformat()
    except (HttpError, KeyError, TypeError, ValueError):
        return _item(
            "weather",
            "unavailable",
            title,
            _copy("The local forecast is temporarily unavailable.", "ಸ್ಥಳೀಯ ಹವಾಮಾನ ಮುನ್ಸೂಚನೆ ಸದ್ಯಕ್ಕೆ ಲಭ್ಯವಿಲ್ಲ."),
            "open_meteo",
        )

    name = (village or {}).get("name")
    name_kn = (village or {}).get("name_kn") or name
    en = f"{name}. " if name else ""
    kn = f"{name_kn}. " if name_kn else ""
    en_parts, kn_parts = [], []
    for entry in days:
        day = entry["date"]
        chance = _number(entry["precipitation_probability_max_pct"])
        mm = _number(entry["precipitation_mm"])
        en_parts.append(f"{day}, hourly rain chance up to {chance}%, {mm} mm forecast.")
        kn_parts.append(f"{day}, ಗಂಟೆವಾರು ಮಳೆಯ ಸಾಧ್ಯತೆ {chance}% ವರೆಗೆ, ಅಂದಾಜು {mm} ಮಿಮೀ.")
    return _item(
        "weather",
        "current",
        title,
        _copy(en + " ".join(en_parts), kn + " ".join(kn_parts)),
        "open_meteo",
        date=issued,
        fetched_at=fetched_at,
        days=days,
        location=_copy(name, name_kn) if name else None,
    )


def _reviewed_notice(commodity: str | None, district: str | None, today: date) -> dict | None:
    if not commodity or not district:
        return None
    for notice in sorted(_config()["notices"], key=lambda n: n["issued_on"], reverse=True):
        if (
            notice["commodity"].casefold() == commodity.casefold()
            and district.casefold() in {value.casefold() for value in notice["districts"]}
            and max(notice["issued_on"], notice["reviewed_on"]) <= today <= notice["valid_until"]
        ):
            return notice
    return None


def _advisory_item(commodity: str | None, district: str | None, today: date) -> dict:
    title = _copy("Official farm advisory", "ಅಧಿಕೃತ ಕೃಷಿ ಸಲಹೆ")
    notice = _reviewed_notice(commodity, district, today)
    synced = imd_refresh.read_state().bulletin
    if synced and max(synced.issue_date, synced.verified_at.astimezone(INDIA).date()) <= today:
        return _synced_advisory(title, synced, notice, today)
    if notice:
        issued = notice["issued_on"].isoformat()
        return _item(
            "advisory",
            "current",
            title,
            notice["summary"],
            notice["source"],
            date=issued,
            issued_on=issued,
            checked_on=notice["reviewed_on"].isoformat(),
            valid_until=notice["valid_until"].isoformat(),
            bulletin=notice["bulletin"],
        )
    return _item(
        "advisory",
        "reference",
        title,
        _copy("Check the IMD bulletin for your district.", "ನಿಮ್ಮ ಜಿಲ್ಲೆಯ ಸಲಹೆಗಾಗಿ ಐಎಂಡಿ ಬುಲೆಟಿನ್ ನೋಡಿ."),
        "imd",
    )


_WARNING_NAMES = {
    "thunderstorm": _copy("thunderstorms", "ಗುಡುಗು ಮಿಂಚು"),
    "gusty_wind": _copy("gusty winds", "ಬಿರುಗಾಳಿ"),
    "heavy_rainfall": _copy("heavy rain", "ಭಾರಿ ಮಳೆ"),
    "temperature": _copy("extreme temperatures", "ತೀವ್ರ ತಾಪಮಾನ"),
}


def _synced_advisory(title: dict, bulletin: imd_refresh.Bulletin, notice: dict | None, today: date) -> dict:
    scope = _copy(
        "Read the official Karnataka bulletin for advice by district and crop.",
        "ಜಿಲ್ಲೆ ಮತ್ತು ಬೆಳೆಗೆ ಸಂಬಂಧಿಸಿದ ಸಲಹೆಗಾಗಿ ಕರ್ನಾಟಕದ ಅಧಿಕೃತ ಬುಲೆಟಿನ್ ನೋಡಿ.",
    )
    active = bulletin.coverage_start <= today <= bulletin.coverage_end
    summary = scope
    if today > bulletin.coverage_end:
        summary = _copy("The latest verified bulletin has expired.", "ಕೊನೆಯ ಪರಿಶೀಲಿಸಿದ ಬುಲೆಟಿನ್ ಅವಧಿ ಮುಗಿದಿದೆ.")
    elif active:
        categories = [_WARNING_NAMES[key] for key in bulletin.warning_categories if key in _WARNING_NAMES]
        if categories:
            en = ", ".join(category["en"] for category in categories)
            kn = ", ".join(category["kn"] for category in categories)
            summary = _copy(
                f"The Karnataka bulletin warns of {en}. Open it for affected places and times.",
                f"ಕರ್ನಾಟಕ ಬುಲೆಟಿನ್‌ನಲ್ಲಿ {kn} ಕುರಿತು ಎಚ್ಚರಿಕೆಗಳಿವೆ. ಸ್ಥಳ ಮತ್ತು ಸಮಯವನ್ನು ಬುಲೆಟಿನ್‌ನಲ್ಲಿ ನೋಡಿ.",
            )
        elif bulletin.warnings_clear:
            summary = _copy(
                f"IMD lists no statewide weather warning in this bulletin. {scope['en']}",
                f"ಈ ಬುಲೆಟಿನ್‌ನಲ್ಲಿ ರಾಜ್ಯಮಟ್ಟದ ಹವಾಮಾನ ಎಚ್ಚರಿಕೆಯನ್ನು ಐಎಂಡಿ ಸೂಚಿಸಿಲ್ಲ. {scope['kn']}",
            )
        if (
            notice
            and notice["issued_on"] == bulletin.issue_date
            and notice["bulletin"] == bulletin.issue_number
            and _config()["imd_publication"]["reviewed_english_sha256"] == bulletin.english_sha256
        ):
            summary = {lang: f"{notice['summary'][lang]} {summary[lang]}" for lang in ("en", "kn")}

    date_issued = bulletin.issue_date.isoformat()
    return _item(
        "advisory",
        "current" if active else "stale" if today > bulletin.coverage_end else "reference",
        title,
        summary,
        "imd",
        date=date_issued,
        issued_on=date_issued,
        valid_until=bulletin.coverage_end.isoformat(),
        bulletin=bulletin.issue_number,
        checked_on=bulletin.verified_at.astimezone(INDIA).date().isoformat(),
        documents=[
            {
                "lang": "kn",
                "label": _copy("Official Kannada PDF", "ಅಧಿಕೃತ ಕನ್ನಡ ಪಿಡಿಎಫ್"),
                "url": f"/api/farm-brief/imd/kn/{bulletin.kannada_sha256}",
            },
            {
                "lang": "en",
                "label": _copy("Official English PDF", "ಅಧಿಕೃತ ಇಂಗ್ಲಿಷ್ ಪಿಡಿಎಫ್"),
                "url": f"/api/farm-brief/imd/en/{bulletin.english_sha256}",
            },
        ],
    )


def build_brief(
    frame: pd.DataFrame | None,
    commodity: str | None = None,
    market: str | None = None,
    district: str | None = None,
    *,
    fetched_at: str | None = None,
    refresh_complete: bool | None = None,
    village: dict | None = None,
    village_id: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    today: date | None = None,
) -> dict:
    """Build at most one item per source category without triggering a price-board refresh."""
    today = today or datetime.now(INDIA).date()
    commodity, market, district = ((value or "").strip() or None for value in (commodity, market, district))
    if village is None and village_id:
        from maaru.geo.route import village_by_id

        try:
            village = village_by_id(village_id)
        except (OSError, ValueError):
            village = None

    items = []
    if commodity:
        items.append(_price_item(frame, commodity, market, district, today, fetched_at, refresh_complete))
    items.append(_weather_item(village, latitude, longitude, today))
    items.append(_advisory_item(commodity, district, today))
    districts = sorted(frame["district"].dropna().unique()) if frame is not None else []
    return {
        "as_of": today.isoformat(),
        "commodity": commodity,
        "market": market,
        "district": district,
        "districts": [value for value in districts if value],
        "items": items,
    }
