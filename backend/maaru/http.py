"""One polite HTTP client for every external source (golden rule 9).

* Sends the generic `HTTP_USER_AGENT` from `.env`, never a personal email.
* Waits `min_interval` seconds between requests to the same host.
* Retries 429/5xx with backoff.
* Caches responses on disk, keyed by the URL **with secrets stripped**, so a key change
  doesn't bust the cache and no key is ever written to disk.
"""

from __future__ import annotations

import hashlib
import json
import logging
import ssl
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

from maaru.config import REPO_ROOT, settings
from maaru.redact import redact, secret_values, strip_secrets

# httpx logs full request URLs (including query-string keys) at INFO. Keep it quiet.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

DEFAULT_CACHE_DIR = REPO_ROOT / "data" / "interim" / "http_cache"
RETRY_STATUSES = {429, 500, 502, 503, 504}


class HttpError(RuntimeError):
    pass


@dataclass(frozen=True)
class Fetched:
    url: str  # secrets stripped
    status: int
    body: bytes
    fetched_at: str
    from_cache: bool

    def json(self) -> Any:
        return json.loads(self.body)


class PoliteClient:
    def __init__(
        self,
        *,
        user_agent: str | None = None,
        min_interval: float = 1.0,
        cache_dir: Path | None = DEFAULT_CACHE_DIR,
        max_retries: int = 3,
        timeout: float = 60.0,
        transport: httpx.BaseTransport | None = None,
        sleep=time.sleep,
        extra_ca: Path | None = None,
    ):
        ua = user_agent or settings().http_user_agent
        if not ua:
            raise HttpError("HTTP_USER_AGENT is not set in .env (use a generic client name, not an email)")
        if "@" in ua:
            raise HttpError("HTTP_USER_AGENT must not contain an email address")
        self.min_interval = min_interval
        self.cache_dir = cache_dir
        self.max_retries = max_retries
        self._sleep = sleep
        self._last_hit: dict[str, float] = {}
        verify: ssl.SSLContext | bool = True
        if extra_ca is not None:
            # Some Karnataka government servers omit their intermediate certificate. Verification stays ON:
            # the public intermediate (config/certs/, from the CA's own download address) only completes the
            # chain up to a root that certifi already trusts.
            import certifi

            verify = ssl.create_default_context(cafile=certifi.where())
            verify.load_verify_locations(cafile=str(extra_ca))
        self._client = httpx.Client(
            headers={"User-Agent": ua}, timeout=timeout, transport=transport, verify=verify
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> PoliteClient:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # -- cache ---------------------------------------------------------------------
    def _cache_paths(self, safe_url: str) -> tuple[Path, Path] | None:
        if self.cache_dir is None:
            return None
        h = hashlib.sha256(safe_url.encode()).hexdigest()
        base = self.cache_dir / h[:2] / h
        return base.with_suffix(".body"), base.with_suffix(".meta.json")

    def _read_cache(self, safe_url: str) -> Fetched | None:
        paths = self._cache_paths(safe_url)
        if not paths or not paths[0].exists() or not paths[1].exists():
            return None
        meta = json.loads(paths[1].read_text(encoding="utf-8"))
        return Fetched(safe_url, meta["status"], paths[0].read_bytes(), meta["fetched_at"], True)

    def _write_cache(self, f: Fetched) -> None:
        paths = self._cache_paths(f.url)
        if not paths:
            return
        paths[0].parent.mkdir(parents=True, exist_ok=True)
        paths[0].write_bytes(f.body)
        paths[1].write_text(
            json.dumps({"url": f.url, "status": f.status, "fetched_at": f.fetched_at}), "utf-8"
        )

    # -- fetch ---------------------------------------------------------------------
    def _wait_turn(self, host: str) -> None:
        last = self._last_hit.get(host)
        if last is not None:
            gap = self.min_interval - (time.monotonic() - last)
            if gap > 0:
                self._sleep(gap)
        self._last_hit[host] = time.monotonic()

    def _bounded_get(self, url: str, max_bytes: int) -> httpx.Response:
        with self._client.stream("GET", url, headers={"Accept-Encoding": "identity"}) as response:
            length = response.headers.get("Content-Length", "")
            if length.isdecimal() and int(length) > max_bytes:
                raise HttpError("Response exceeded the download limit")
            if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                raise HttpError("Unexpected encoding for a bounded download")
            content = bytearray()
            for chunk in response.iter_bytes():
                if len(content) + len(chunk) > max_bytes:
                    raise HttpError("Response exceeded the download limit")
                content.extend(chunk)
            return httpx.Response(
                response.status_code,
                headers=response.headers,
                content=bytes(content),
                request=response.request,
            )

    def get(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        *,
        use_cache: bool = True,
        max_bytes: int | None = None,
    ) -> Fetched:
        full = str(httpx.URL(url, params=params or {}))
        safe = strip_secrets(full)
        secrets = secret_values(params)
        if use_cache and (hit := self._read_cache(safe)):
            if max_bytes is not None and len(hit.body) > max_bytes:
                raise HttpError("Cached response exceeded the download limit")
            return hit
        host = urlsplit(full).netloc
        for attempt in range(self.max_retries + 1):
            self._wait_turn(host)
            try:
                resp = self._client.get(full) if max_bytes is None else self._bounded_get(full, max_bytes)
            except httpx.HTTPError as exc:
                if attempt == self.max_retries:
                    raise HttpError(f"GET {safe} failed: {redact(str(exc), secrets)[:300]}") from None
                self._sleep(2**attempt)
                continue
            if resp.status_code in RETRY_STATUSES and attempt < self.max_retries:
                self._sleep(2**attempt)
                continue
            if resp.status_code >= 400:
                raise HttpError(f"GET {safe} -> HTTP {resp.status_code}: {redact(resp.text, secrets)[:200]}")
            fetched = Fetched(
                safe, resp.status_code, resp.content, datetime.now(UTC).isoformat(timespec="seconds"), False
            )
            if use_cache:
                self._write_cache(fetched)
            return fetched
        raise HttpError(f"GET {safe} gave up after {self.max_retries} retries")  # pragma: no cover
