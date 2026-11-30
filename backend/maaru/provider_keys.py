"""Round-robin authentication for independent Gemini projects and Sarvam accounts.

Only selection and cooldown updates hold the lock. A possibly billed request is never
replayed after a timeout or server error. All callers share the pool within the API process.
"""

from __future__ import annotations

import math
import time
from email.utils import parsedate_to_datetime
from functools import lru_cache
from threading import Lock

import httpx
from pydantic import SecretStr

from maaru.config import Provider, Settings

# Operational retry defaults (seconds), used when the service gives no retry time.
RATE_PAUSE = 60
ACCOUNT_PAUSE = 900
OUTAGE_PAUSE = 15


class KeyPool:
    def __init__(self, keys: tuple[SecretStr, ...]):
        self.keys = keys
        self.next_slot = 0
        self.lock = Lock()
        self.until: dict[tuple[int | None, str], float] = {}

    def take(self, scope: str, attempted: set[int]) -> int | None:
        with self.lock:
            now = time.monotonic()
            if self.until.get((None, scope), 0) > now:
                return None
            for offset in range(len(self.keys)):
                i = (self.next_slot + offset) % len(self.keys)
                if i in attempted or max(self.until.get((i, s), 0) for s in ("*", scope)) > now:
                    continue
                self.next_slot = (i + 1) % len(self.keys)
                return i
        return None

    def pause(self, slot: int | None, scope: str, seconds: float) -> None:
        with self.lock:
            where = (slot, scope)
            self.until[where] = max(self.until.get(where, 0), time.monotonic() + seconds)


@lru_cache(maxsize=8)
def _pool(provider: Provider, keys: tuple[SecretStr, ...]) -> KeyPool:
    return KeyPool(keys)


def _error_body(response: httpx.Response) -> dict:
    try:
        body = response.json()
    except ValueError:
        return {}
    error = body.get("error") if isinstance(body, dict) else None
    return error if isinstance(error, dict) else {}


def gemini_text(response: httpx.Response, error: type[RuntimeError]) -> str:
    try:
        parts = response.json()["candidates"][0]["content"]["parts"]
        text = "".join(p["text"] for p in parts if "text" in p and not p.get("thought"))
        if text.strip():
            return text
    except (ValueError, TypeError, KeyError, IndexError, AttributeError):
        pass
    raise error("Gemini returned no usable text")


def _delay(response: httpx.Response, details: list[dict], default: int) -> float:
    delays = []
    header = response.headers.get("retry-after", "")
    try:
        if header.isdigit():
            delays.append(float(header))
        elif header:
            delays.append(parsedate_to_datetime(header).timestamp() - time.time())
    except (ValueError, TypeError, OverflowError, OSError):
        pass
    for detail in details:
        value = str(detail.get("retryDelay", ""))
        if value.endswith("s"):
            try:
                delays.append(float(value[:-1]))
            except ValueError:
                pass
    return max((d for d in delays if math.isfinite(d) and d >= 0), default=default)


def provider_post(
    s: Settings, provider: Provider, scope: str, url: str, error: type[RuntimeError], **kwargs
) -> httpx.Response:
    keys = s.provider_keys(provider)
    if not keys:
        raise error(f"No {provider} credentials configured")
    pool = _pool(provider, keys)
    header = "x-goog-api-key" if provider == "gemini" else "api-subscription-key"
    attempted: set[int] = set()
    while (slot := pool.take(scope, attempted)) is not None:
        attempted.add(slot)
        headers = {header: keys[slot].get_secret_value(), "User-Agent": s.http_user_agent or "maaru"}
        try:
            response = httpx.post(url, headers=headers, **kwargs)
        except httpx.HTTPError as exc:
            pool.pause(None, scope, OUTAGE_PAUSE)
            raise error(f"{provider} request failed ({type(exc).__name__})") from None
        if response.is_success:
            return response

        status = response.status_code
        body = _error_body(response)
        code = body.get("code")
        raw_details = body.get("details")
        details = [d for d in raw_details if isinstance(d, dict)] if isinstance(raw_details, list) else []
        invalid_key = any(
            d.get("reason") in ("API_KEY_INVALID", "API_KEY_EXPIRED", "API_KEY_SERVICE_BLOCKED")
            for d in details
        )
        leaked_key = "api key was reported as leaked" in str(body.get("message", "")).lower()
        if status == 401 or (
            status in (400, 403) and (invalid_key or leaked_key or code == "invalid_api_key_error")
        ):
            pool.pause(slot, "*", _delay(response, details, ACCOUNT_PAUSE))
        elif status == 402 or code == "seat_budget_exhausted_error":
            pool.pause(slot, "*", _delay(response, details, ACCOUNT_PAUSE))
        elif (
            status == 429 and code not in ("model_rate_limit_exceeded_error", "audio_duration_busy_error")
        ) or (status == 503 and code == "rate_limit_exceeded_error"):
            pool.pause(slot, scope, _delay(response, details, RATE_PAUSE))
        else:
            if status == 429 or status >= 500:
                pool.pause(None, scope, _delay(response, details, OUTAGE_PAUSE))
            # Provider error bodies may contain credentials or user input.
            raise error(f"{provider} returned HTTP {status}")
    raise error(f"{provider} temporarily unavailable for this service")


def gemini_generate(
    s: Settings, body: dict, error: type[RuntimeError], timeout: float = 60
) -> httpx.Response:
    """generateContent on LLM_MODEL; if Google answers "overloaded" (HTTP 503), or the model is paused
    after one, try the configured fallback model once (D86). A 503 means the request was not processed,
    so this is not a replay of a billed request; timeouts and other errors are never retried (module rule
    above)."""
    import yaml

    from maaru.config import REPO_ROOT

    cfg = yaml.safe_load((REPO_ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))["gemini"]
    if not s.llm_model:
        raise error("LLM_MODEL not set in .env")
    models = [s.llm_model]
    if cfg.get("fallback_model") and cfg["fallback_model"] != s.llm_model:
        models.append(cfg["fallback_model"])
    for i, model in enumerate(models):
        url = f"{cfg['base_url']}/models/{model}:generateContent"
        try:
            return provider_post(s, "gemini", model, url, error, json=body, timeout=timeout)
        except error as exc:
            msg = str(exc)
            if "returned HTTP 503" in msg:
                _OVERLOADED[model] = time.monotonic() + OUTAGE_PAUSE
            # paused after a 503 we saw -> fallback; after a timeout -> stop (no replay of a billed call)
            overloaded = "returned HTTP 503" in msg or (
                "temporarily unavailable" in msg and _OVERLOADED.get(model, 0) > time.monotonic()
            )
            if not overloaded or i + 1 == len(models):
                raise
    raise error("gemini unavailable")  # pragma: no cover


_OVERLOADED: dict[str, float] = {}  # model -> until when its pause is known to be an overload (HTTP 503)

