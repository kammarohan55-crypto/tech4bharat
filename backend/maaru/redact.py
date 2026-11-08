"""Keep secrets out of URLs, logs and the manifest."""

from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

SECRET_PARAMS = {
    "api-key",
    "api_key",
    "apikey",
    "key",
    "token",
    "access_token",
    "auth",
    "secret",
    "subscription-key",
}
_LONG_HEX = re.compile(r"[0-9a-fA-F]{32,}")  # no word boundary: catch keys glued to text


def strip_secrets(url: str) -> str:
    """Remove secret-looking query parameters (e.g. data.gov.in's `api-key`) from a URL."""
    parts = urlsplit(url)
    kept = [
        (k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k.lower() not in SECRET_PARAMS
    ]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(kept), parts.fragment))


def secret_values(params: dict | None) -> list[str]:
    """The values of secret-looking query parameters, so they can be masked verbatim."""
    return [str(v) for k, v in (params or {}).items() if k.lower() in SECRET_PARAMS and v]


def redact(text: str, secrets: list[str] | None = None) -> str:
    """Mask known secret values and any long hex token (API keys) in free text.

    Always redact BEFORE truncating, so a cut-off key fragment can't survive."""
    for s in secrets or []:
        if s:
            text = text.replace(s, "[REDACTED]")
    return _LONG_HEX.sub("[REDACTED]", text)
