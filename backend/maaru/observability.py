"""Error monitoring with Sentry (D66), privacy first.

Enabled only when SENTRY_DSN is set in `.env`. Sends errors (and a sample of traces if
SENTRY_TRACES_SAMPLE_RATE is set) with: no PII (no IP, no cookies), no request bodies (photos, voice and typed
text never leave), no query strings (village searches), no local variables in stack frames (no keys or farmer
words), and every string passed through the same secret redactor the HTTP client uses.
"""

from __future__ import annotations

import subprocess

from maaru import __version__
from maaru.config import REPO_ROOT, settings
from maaru.redact import redact


def _release() -> str:
    try:
        sha = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        sha = ""
    return f"maaru-mitra@{__version__}" + (f"+{sha}" if sha else "")


TEXT_KEYS = {"value", "message", "formatted"}  # free text where a leaked key could appear


def _scrub(obj, secrets: list[str], key: str = ""):
    """Exact configured secrets are masked everywhere; the generic long-hex masking runs only on free text,
    because Sentry's own event/trace ids are hex and must survive (a masked id makes the envelope invalid)."""
    if isinstance(obj, str):
        if key in TEXT_KEYS:
            return redact(obj, secrets)
        for s in secrets:
            obj = obj.replace(s, "[REDACTED]")
        return obj
    if isinstance(obj, dict):
        return {k: _scrub(v, secrets, k) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_scrub(v, secrets, key) for v in obj]
    return obj


def _secrets() -> list[str]:
    s = settings()
    vals = [getattr(s, f) for f in type(s).model_fields]
    vals.extend((*s.gemini_extra_keys, *s.sarvam_extra_keys))
    return [v.get_secret_value() for v in vals if hasattr(v, "get_secret_value") and v.get_secret_value()]


def before_send(event: dict, _hint=None) -> dict:
    req = event.get("request") or {}
    for k in ("data", "cookies", "query_string", "env"):
        req.pop(k, None)
    if "headers" in req:
        req["headers"] = {
            h: v for h, v in req["headers"].items() if h.lower() in {"user-agent", "content-type"}
        }
    event.pop("user", None)
    scrubbed = _scrub(event, _secrets())
    return scrubbed if isinstance(scrubbed, dict) else event


def init_sentry(component: str) -> bool:
    s = settings()
    if not s.sentry_dsn or not s.sentry_dsn.get_secret_value():
        return False
    import sentry_sdk

    sentry_sdk.init(
        dsn=s.sentry_dsn.get_secret_value(),
        environment=s.sentry_environment or "development",
        release=_release(),
        send_default_pii=False,
        max_request_body_size="never",
        include_local_variables=False,
        traces_sample_rate=float(s.sentry_traces_sample_rate or 0.0),
        before_send=before_send,
        before_send_transaction=before_send,
    )
    sentry_sdk.set_tag("component", component)
    return True
