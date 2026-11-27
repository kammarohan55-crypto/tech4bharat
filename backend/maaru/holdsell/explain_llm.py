"""F17 "why this outlook": Gemini phrases a code-computed evidence pack in Kannada and English.

Golden rule 5: the LLM only phrases numbers that code computed.

The LLM never sees the raw pack. Code builds a small *facts* view from whitelisted fields only (no farmer
data can reach the prompt), with every number already rounded the way the UI shows it. The answer is
accepted only if:
  - it is a JSON object {"kn": [...], "en": [...]} with 1-4 short sentences per language,
    Kannada script in "kn" and none in "en";
  - every number in it (digits in any script, ₹ amounts, percentages and spelled-out number words in
    English or Kannada) equals a number in the facts view. ₹ amounts must match a rupee fact and
    percentages a percentage fact; years and month counts pass only if they are in the facts.
Anything else -> None, and the caller shows the template text instead.

Accepted answers and guard rejections are cached under data/interim/explain_cache/ by the sha256 of the
canonical pack (plus prompt version and model), so each weekly release calls the API once per crop.
Transport errors are not cached. The API key is never printed or logged.

Known limits of a numbers guard: it cannot tell "rose 5.4%" from "fell 5.4%" (signs are words, so
both directions of a fact are allowed), and it does not check that a number sits next to the right
fact (two true numbers can be paired wrongly). "one"/"ಒಂದು" are not checked because they double as "a".

Live check: python -m maaru.holdsell.explain_llm paddy
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import unicodedata
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import httpx
import yaml

from maaru.config import REPO_ROOT, settings
from maaru.redact import redact

log = logging.getLogger(__name__)

PROMPT_VERSION = "explain-v1"
CACHE_DIR = REPO_ROOT / "data" / "interim" / "explain_cache"
MAX_SENTENCES = 4
MAX_CHARS = 260  # per sentence; Kannada needs more characters than English for the same sentence
ATTEMPTS = 2  # the second attempt is told why the first was rejected (or retries a failed call)
MAX_OUTPUT_TOKENS = 1024  # a good answer is ~300 tokens

# ---------------------------------------------------------------------------------------------------
# Facts view: the only thing the LLM sees. Built by code from the pack; every number is display-rounded.
# Key suffixes give the number's kind for the guard: *_rs rupees, *_pct / *_pts percentages, else counts.
# ---------------------------------------------------------------------------------------------------

_FAMILY = {
    "price": "recent movement of this crop's market price",
    "msp": "market price compared with the minimum support price (MSP)",
    "season": "the usual price pattern for this time of year",
    "rain": "monsoon rain in this crop's districts",
    "water": "water stored in the reservoirs feeding this crop's districts",
    "arrivals": "how much of this crop is reaching Karnataka mandis",
}
# driver value key -> (what it measures, period numbers the reader sees). Wording follows issue.py.
_MEASURE = {
    "vs_13w_pct": (
        "price now compared with 13 weeks (3 months) ago",
        {"period_weeks": 13, "period_months": 3},
    ),
    "vs_52w_pct": (
        "price now compared with its middle value over the last 52 weeks (12 months)",
        {"period_weeks": 52, "period_months": 12},
    ),
    "vs_msp_pct": ("market price compared with the latest MSP", {}),
    "storage_pct": ("reservoir water now, as a share of the most they have held", {}),
    "anomaly_pts": (
        "reservoir water compared with the 10-year middle value for this week",
        {"period_years": 10},
    ),
    "sw_dep_pct": ("southwest monsoon rain compared with the previous 20 years", {"period_years": 20}),
    "ne_dep_pct": ("northeast monsoon rain compared with normal", {}),
    "arrivals_4w_pct": (
        "arrivals in the last 4 weeks compared with the previous 5 years",
        {"period_weeks": 4, "period_years": 5},
    ),
}
_GUARD = {
    "out_of_range": "today's situation is unlike most past years, so this outlook is less sure than usual",
}
_ENSO = {"el_nino": "El Niño", "la_nina": "La Niña", "neutral": "neutral (neither El Niño nor La Niña)"}


def _r(v: float, digits: int, mode=ROUND_HALF_UP) -> Decimal:
    return Decimal(str(float(v))).quantize(Decimal(1).scaleb(-digits), rounding=mode)


def _pct(v: float) -> float:
    return float(_r(v, 1))


def _rs(v: float) -> int:
    return int(_r(v, 0))


def facts(pack: dict) -> dict:
    """Whitelisted, display-rounded view of an evidence pack (see module docstring)."""
    f: dict[str, Any] = {}
    if pack.get("crop") or pack.get("crop_kn"):
        f["crop"] = {k: v for k, v in (("en", pack.get("crop")), ("kn", pack.get("crop_kn"))) if v}
    f["price_now_rs"] = _rs(pack["base_price"])
    msp = pack.get("msp") or {}
    if msp.get("price") is not None:
        f["msp_rs"] = _rs(msp["price"])
    f["outlook"] = [
        {
            "months_ahead": int(w["h"]),
            "low_rs": _rs(w["p10"]),
            "middle_rs": _rs(w["p50"]),
            "high_rs": _rs(w["p90"]),
        }
        for w in pack.get("windows", [])
    ]

    signals = []
    for d in pack.get("drivers") or []:
        fam = d.get("family")
        s: dict[str, Any] = {
            "signal": _FAMILY.get(fam, str(fam)),
            "in_past_years_went_with": "higher prices later"
            if d.get("direction") == "up"
            else "lower prices later",
        }
        measures = []
        for k, v in (d.get("values") or {}).items():
            if v is None:
                continue
            what, periods = _MEASURE.get(k, (k.replace("_", " "), {}))
            unit = "value_pts" if k.endswith("_pts") else "value_pct"
            measures.append({"what": what, unit: _pct(v), **periods})
        if measures:
            s["measures"] = measures
        signals.append(s)
    f["signals"] = signals

    past = []
    for h, b in sorted((pack.get("base_rates") or {}).items(), key=lambda kv: int(kv[0])):
        if not b or not b.get("years"):
            continue
        row: dict[str, Any] = {
            "months_ahead": int(h),
            "years_checked": int(b["years"]),
            "years_price_was_higher": int(b["years_up"]),
            "years_price_was_not_higher": int(b["years"]) - int(b["years_up"]),
        }
        for src, dst in (
            ("median_change_pct", "middle_change_pct"),
            ("worst_change_pct", "worst_change_pct"),
            ("best_change_pct", "best_change_pct"),
        ):
            if b.get(src) is not None:
                row[dst] = _pct(b[src])
        if b.get("first_year") is not None:
            row["from_year"] = int(b["first_year"])
        if b.get("last_year") is not None:
            row["to_year"] = int(b["last_year"])
        past.append(row)
    if past:
        f["past_years_same_season"] = {
            "meaning": "in past years at this same week: how often the price that many months later was "
            "higher than the price at this week, and by how much it changed",
            "rows": past,
        }

    an = pack.get("analogs") or {}
    similar = [
        {
            "year": int(a["year"]),
            "after": [
                {"months_ahead": int(h), "change_pct": _pct(v)}
                for h, v in sorted((a.get("change_pct") or {}).items(), key=lambda kv: int(kv[0]))
                if v is not None
            ],
        }
        for a in an.get("analogs") or []
    ]
    if similar:
        f["similar_past_years"] = similar
        if an.get("enso") in _ENSO:
            f["similar_past_years_ocean_pattern"] = _ENSO[an["enso"]]
    else:
        f["similar_past_years_note"] = "no past year was close enough to this one"

    acc = []
    for h, a in sorted((pack.get("accuracy") or {}).items(), key=lambda kv: int(kv[0])):
        row = {"months_ahead": int(h)}
        for k, v in (a or {}).items():
            if v is None:
                continue
            row[k] = _pct(v) if k.endswith(("_pct", "_pts")) else _rs(v)
        acc.append(row)
    if acc:
        f["past_accuracy_of_this_outlook"] = acc

    warnings = [_GUARD.get(g, str(g)) for g in pack.get("guards") or []]
    if warnings:
        f["warnings"] = warnings
    return f


# ---------------------------------------------------------------------------------------------------
# Number guard
# ---------------------------------------------------------------------------------------------------

_NUM = re.compile(r"\d(?:[\d,]*\d)?(?:\.\d+)?")
_MONEY_BEFORE = re.compile(r"(?:₹|\brs\.?|\binr|ರೂ\.?|ರೂಪಾಯಿ)\s*$")
_MONEY_AFTER = re.compile(r"^\s*(?:rupee|rs\b|ರೂ)")
_PCT_BEFORE = re.compile(r"(?:ಶೇಕಡಾ?|ಶೇ\.?)\s*$")
_PCT_AFTER = re.compile(r"^\s*(?:%|per\s?cent|ಶೇ)")
_KN_BLOCK = re.compile(r"[ಀ-೿]+")

_EN_WORDS = {
    "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100, "thousand": 1000,
    "lakh": 100000, "lakhs": 100000, "crore": 10**7, "crores": 10**7, "million": 10**6, "billion": 10**9,
    "half": 0.5, "quarter": 0.25, "twice": 2, "double": 2, "thrice": 3, "triple": 3, "dozen": 12,
}  # fmt: skip
_EN_WORD_RE = re.compile(r"\b(" + "|".join(sorted(_EN_WORDS, key=len, reverse=True)) + r")\b", re.IGNORECASE)

# Kannada number words: (stem, value, allowed next characters). Words ending in ು inflect on the stem
# without ು (ಮೂರು -> ಮೂರರಲ್ಲಿ, ಮೂರನೇ, ಮೂರೂ); the next-character set keeps look-alikes out (ಮೂರ್ಖ, ಆರಂಭ, ಹತ್ತಿರ).
_U_NEXT = frozenset("ುೂರನಕೇ")
_A_NEXT = frozenset("ದಕರವಾ")
_ANY = None  # tens compounds (ಇಪ್ಪತ್ತೊಂದು = 21...): any continuation is still a number word -> value unknown
_KN_U = {
    "ಎರಡು": 2, "ಮೂರು": 3, "ನಾಲ್ಕು": 4, "ಐದು": 5, "ಆರು": 6, "ಏಳು": 7, "ಎಂಟು": 8, "ಒಂಬತ್ತು": 9, "ಹತ್ತು": 10,
    "ಹನ್ನೊಂದು": 11, "ಹನ್ನೆರಡು": 12, "ಹದಿಮೂರು": 13, "ಹದಿನಾಲ್ಕು": 14, "ಹದಿನೈದು": 15, "ಹದಿನಾರು": 16,
    "ಹದಿನೇಳು": 17, "ಹದಿನೆಂಟು": 18, "ಹತ್ತೊಂಬತ್ತು": 19, "ನೂರು": 100, "ದುಪ್ಪಟ್ಟು": 2,
}  # fmt: skip
_KN_TENS = {"ಇಪ್ಪತ್ತ": 20, "ಮೂವತ್ತ": 30, "ನಲವತ್ತ": 40, "ಐವತ್ತ": 50, "ಅರವತ್ತ": 60, "ಎಪ್ಪತ್ತ": 70, "ಎಂಬತ್ತ": 80,
            "ತೊಂಬತ್ತ": 90}  # fmt: skip
_KN_A = {"ಸಾವಿರ": 1000, "ಲಕ್ಷ": 100000, "ಕೋಟಿ": 10**7, "ಅರ್ಧ": 0.5}
_KN_WORDS: list[tuple[str, float, frozenset | None]] = sorted(
    [(w[:-1], v, _U_NEXT) for w, v in _KN_U.items()]
    + [(w, v, _ANY) for w, v in _KN_TENS.items()]
    + [(w, v, _A_NEXT) for w, v in _KN_A.items()],
    key=lambda t: len(t[0]),
    reverse=True,
)


class Allowed:
    """Numbers a reader of the facts could see, by kind. Signs are dropped (direction is in the words)."""

    def __init__(self) -> None:
        self.money: set[Decimal] = set()
        self.pct: set[Decimal] = set()
        self.any: set[Decimal] = set()

    def add(self, kind: str, v: float) -> None:
        v = abs(float(v))
        if kind == "pct":  # the UI shows 0 or 1 decimals; allow both half-up and half-even at 0 decimals
            vals = {_r(v, 1), _r(v, 0), _r(v, 0, ROUND_HALF_EVEN)}
            self.pct |= vals
        elif kind == "money":
            vals = {_r(v, 0)}
            self.money |= vals
        else:
            vals = {Decimal(str(v))}
        self.any |= vals


def allowed_numbers(f: Any, key: str = "", out: Allowed | None = None) -> Allowed:
    out = out or Allowed()
    if isinstance(f, dict):
        for k, v in f.items():
            if str(k).replace(".", "", 1).isdigit():
                out.add("count", float(k))
            allowed_numbers(v, str(k), out)
    elif isinstance(f, list):
        for v in f:
            allowed_numbers(v, key, out)
    elif isinstance(f, bool) or f is None:
        pass
    elif isinstance(f, int | float):
        kind = "money" if key.endswith("_rs") else "pct" if key.endswith(("_pct", "_pts")) else "count"
        out.add(kind, f)
    elif isinstance(f, str):  # numbers inside fact wording ("13 weeks") count too
        for m in _NUM.finditer(_ascii_digits(f)):
            out.add("count", float(m.group().replace(",", "")))
    return out


def _ascii_digits(text: str) -> str:
    """Map decimal digits of any script (Kannada ೦-೯, Devanagari, full-width...) to 0-9."""
    return "".join(str(d) if (d := unicodedata.decimal(ch, None)) is not None else ch for ch in text)


def _check_numbers(text: str, allowed: Allowed) -> str | None:
    """None if every number in `text` is allowed, else the reason."""
    for ch in text:  # ½, ², Roman numerals, CJK numerals...: numeric but not a plain digit
        if unicodedata.decimal(ch, None) is None and unicodedata.numeric(ch, None) is not None:
            return f"non-digit numeral {ch!r}"
    t = _ascii_digits(text)
    low = t.lower()
    for m in _NUM.finditer(t):
        raw = m.group()
        try:
            v = Decimal(raw.replace(",", ""))
        except InvalidOperation:
            return f"unreadable number {raw!r}"
        before, after = low[max(0, m.start() - 12) : m.start()], low[m.end() : m.end() + 12]
        if _MONEY_BEFORE.search(before) or _MONEY_AFTER.match(after):
            pool, kind = allowed.money, "rupee amount"
        elif _PCT_AFTER.match(after) or _PCT_BEFORE.search(before):
            pool, kind = allowed.pct, "percentage"
        else:
            pool, kind = allowed.any, "number"
        if v not in pool:
            return f"{kind} {raw!r} is not in the evidence"
    for m in _EN_WORD_RE.finditer(t):
        if Decimal(str(_EN_WORDS[m.group().lower()])) not in allowed.any:
            return f"number word {m.group()!r} is not in the evidence"
    for tok in _KN_BLOCK.findall(t):
        for stem, val, nxt in _KN_WORDS:
            if not tok.startswith(stem):
                continue
            rest = tok[len(stem) :]
            if nxt is _ANY:
                if rest and rest[0] not in _U_NEXT:  # compound like ಇಪ್ಪತ್ತೊಂದು: value not parsed
                    return f"number word {tok!r} (write digits)"
            elif rest and rest[0] not in nxt:
                continue
            if Decimal(str(val)) not in allowed.any:
                return f"number word {tok!r} is not in the evidence"
            break
    return None


def _has_kannada_letter(s: str) -> bool:
    return any("ಀ" <= ch <= "೿" and unicodedata.decimal(ch, None) is None for ch in s)


def validate(raw: str, allowed: Allowed) -> tuple[dict | None, str | None]:
    """(clean output, None) if the LLM answer passes every check, else (None, reason)."""
    s = (raw or "").strip()
    if s.startswith("```"):  # tolerate a fenced block; the content is still checked in full
        s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s)
    try:
        obj = json.loads(s)
    except (json.JSONDecodeError, TypeError):
        return None, "not valid JSON"
    if not isinstance(obj, dict):
        return None, "not a JSON object"
    out = {}
    for lang in ("kn", "en"):
        sents = obj.get(lang)
        if not isinstance(sents, list) or not sents:
            return None, f"'{lang}' is missing or empty"
        if len(sents) > MAX_SENTENCES:
            return None, f"'{lang}' has more than {MAX_SENTENCES} sentences"
        clean = []
        for x in sents:
            if not isinstance(x, str) or not x.strip():
                return None, f"'{lang}' has an empty sentence"
            x = " ".join(x.split())
            if len(x) > MAX_CHARS:
                return None, f"'{lang}' sentence longer than {MAX_CHARS} characters"
            if lang == "kn" and not _has_kannada_letter(x):
                return None, "'kn' sentence is not in Kannada script"
            if lang == "en" and _has_kannada_letter(x):
                return None, "'en' sentence contains Kannada script"
            if reason := _check_numbers(x, allowed):
                return None, f"{lang}: {reason}"
            clean.append(x)
        out[lang] = clean
    return out, None


# ---------------------------------------------------------------------------------------------------
# Gemini call (same pattern as maaru.llm.slots._call)
# ---------------------------------------------------------------------------------------------------

SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "kn": {"type": "ARRAY", "items": {"type": "STRING"}},
        "en": {"type": "ARRAY", "items": {"type": "STRING"}},
    },
    "required": ["kn", "en"],
}

PROMPT = """You explain a crop price outlook to a small farmer in Karnataka, India.
Say WHY the outlook looks the way it does, using ONLY the FACTS below.
Our code computed them from real mandi prices.

Return ONLY a JSON object: {"kn": [...], "en": [...]}
- "kn": 2 to 4 short sentences in simple spoken Kannada (Kannada script).
- "en": the same 2 to 4 sentences in simple English.

Rules:
1. Copy every number exactly as it appears in FACTS, in digits (for example 16, ₹2,977, 9.3%).
   Never calculate, round, add, subtract, average or convert a number. Never write a number as a word.
2. Use everyday words a farmer understands.
   Do not say model, quantile, P10, P90, driver, analog, index or base rate.
   In Kannada call MSP "ಕನಿಷ್ಠ ಬೆಂಬಲ ಬೆಲೆ".
3. These signals only went together with price moves in past years; they do not cause them.
   Say "in past years, when ..., prices tended to ...". Never say "because" or "will".
4. Mention past years only as given in FACTS. If FACTS says no similar past year was found, you may say so;
   never invent one.
5. Give no advice: do not tell the farmer to sell, store, wait, borrow or buy, and promise nothing.
   Do not mention dates, the current year, places, people, websites or data sources.
6. In "outlook", low and high give a likely range for each number of months ahead, not a promise.

FACTS:
"""


class ExplainError(RuntimeError):
    pass


def _gemini(prompt: str) -> str:
    s = settings()
    if not s.gemini_api_key or not s.llm_model:
        raise ExplainError("GEMINI_API_KEY / LLM_MODEL not set in .env")
    key = s.gemini_api_key.get_secret_value()
    base = yaml.safe_load((REPO_ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))["gemini"][
        "base_url"
    ]
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseSchema": SCHEMA,
            "temperature": 0,
            "maxOutputTokens": MAX_OUTPUT_TOKENS,  # a looping answer ends fast (and fails the JSON check)
        },
    }
    headers = {"x-goog-api-key": key, "User-Agent": s.http_user_agent or "maaru"}
    try:
        r = httpx.post(f"{base}/models/{s.llm_model}:generateContent", headers=headers, json=body, timeout=60)
    except httpx.HTTPError as exc:
        raise ExplainError(f"LLM request failed: {type(exc).__name__}") from None
    if r.status_code >= 400:
        raise ExplainError(f"LLM HTTP {r.status_code}: {redact(r.text, [key])[:200]}")
    try:
        parts = r.json()["candidates"][0]["content"]["parts"]
        return "".join(p["text"] for p in parts if "text" in p and not p.get("thought"))
    except (KeyError, IndexError, TypeError, ValueError):
        raise ExplainError("LLM response had no text") from None


def build_prompt(f: dict) -> str:
    return PROMPT + json.dumps(f, ensure_ascii=False, indent=1)


# ---------------------------------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------------------------------


def cache_key(pack: dict) -> str:
    canon = json.dumps(
        {"prompt": PROMPT_VERSION, "model": settings().llm_model or "", "evidence": pack},
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def _write_cache(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def explain(
    evidence: dict, *, call: Callable[[str], str] | None = None, cache_dir: Path | None = None
) -> dict | None:
    """{"kn": [...], "en": [...]} (each at most 4 short sentences) or None -> use the templates."""
    try:
        f = facts(evidence)
    except (KeyError, TypeError, ValueError, InvalidOperation) as exc:
        log.warning("explain: malformed evidence pack (%s)", type(exc).__name__)
        return None
    allowed = allowed_numbers(f)
    key = cache_key(evidence)
    path = (cache_dir or CACHE_DIR) / f"{key}.json"

    if path.exists():
        try:
            rec = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            rec = {}
        if rec.get("status") == "rejected":
            return None
        if rec.get("status") == "ok":  # re-check: the guard may have been tightened since
            out, _ = validate(json.dumps(rec.get("text")), allowed)
            if out:
                return out

    call = call or _gemini
    prompt = build_prompt(f)
    reason, raw, failed_call = None, "", False
    for attempt in range(ATTEMPTS):
        p = prompt
        if reason:
            p += (
                f"\n\nYour previous answer was rejected: {reason}. "
                "Use only numbers that appear in FACTS, copied exactly, in digits."
            )
        try:
            raw = call(p)
        except Exception as exc:  # noqa: BLE001 - timeout, HTTP error, no key...: try again, then templates
            log.warning("explain: LLM call failed: %s", redact(str(exc))[:200])
            failed_call = True
            continue
        failed_call = False
        out, reason = validate(raw, allowed)
        if out:
            _write_cache(path, _record(key, "ok", out, None, attempt + 1))
            return out
        log.info("explain: attempt %d rejected: %s", attempt + 1, reason)
    if failed_call or reason is None:  # the last try never reached the guard: don't cache, retry next time
        return None
    _write_cache(path, _record(key, "rejected", None, reason, ATTEMPTS, raw))
    return None


def _record(
    key: str, status: str, text: dict | None, reason: str | None, attempts: int, raw: str = ""
) -> dict:
    return {
        "key": key,
        "prompt_version": PROMPT_VERSION,
        "model": settings().llm_model,
        "status": status,
        "text": text,
        "reason": reason,
        "attempts": attempts,
        "raw_rejected": (raw or "")[:2000] if status == "rejected" else None,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }


def pack_from_release(entry: dict, crop: str | None = None, accuracy: dict | None = None) -> dict:
    """Evidence pack for one crop of reports/storage/<release>/release.json."""
    pack = {
        "crop": crop,
        "crop_kn": entry.get("kn"),
        "base_price": entry["base_price"],
        "windows": entry["windows"],
        "msp": entry.get("msp"),
        "guards": entry.get("guards") or [],
        **(entry.get("evidence") or {}),
    }
    if accuracy:
        pack["accuracy"] = accuracy
    return pack


def _main(argv: list[str] | None = None) -> int:
    import argparse
    import sys

    ap = argparse.ArgumentParser(description="Live check: explain one crop of the latest F17 release.")
    ap.add_argument("crop")
    ap.add_argument("--release", help="reports/storage/<run> folder name (default: LATEST_RELEASE)")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]  # Kannada on a Windows console
    store = REPO_ROOT / "reports" / "storage"
    run = args.release or (store / "LATEST_RELEASE").read_text(encoding="utf-8").strip()
    rel = json.loads((store / run / "release.json").read_text(encoding="utf-8"))
    out = explain(pack_from_release(rel["crops"][args.crop], args.crop))
    print(f"release {run}, crop {args.crop}:")
    print(
        json.dumps(out, ensure_ascii=False, indent=1)
        if out
        else "None (rejected or no LLM): use the templates"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
